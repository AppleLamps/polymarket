"""
Tests for async database and repositories.

Tests cover:
- Database initialization and schema
- Wallet repository CRUD operations
- Trade repository CRUD and queries
- Market repository operations
- Alert repository operations
- Edge cases and error handling
"""
import pytest
from datetime import datetime, timedelta
from typing import Dict, Any

from smart_money_tracker.async_database import AsyncDatabase, create_async_database
from smart_money_tracker.constants import (
    TradeResult,
    TradeSide,
    TradeOutcome,
    MarketStatus,
)


# ============================================================================
# DATABASE INITIALIZATION TESTS
# ============================================================================

class TestAsyncDatabaseInit:
    """Tests for database initialization."""
    
    @pytest.mark.asyncio
    async def test_create_database(self, temp_db_path: str):
        """Test database creation."""
        db = await create_async_database(temp_db_path)
        
        assert db is not None
        assert db._connection is not None
        
        await db.close()
    
    @pytest.mark.asyncio
    async def test_schema_creation(self, async_database: AsyncDatabase):
        """Test that all tables are created."""
        db = async_database
        
        # Check tables exist by querying them
        async with db.connection() as conn:
            tables = ['wallets', 'trades', 'markets', 'alerts', 'performance_snapshots']
            
            for table in tables:
                cursor = await conn.execute(
                    f"SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                    (table,)
                )
                result = await cursor.fetchone()
                assert result is not None, f"Table {table} should exist"
    
    @pytest.mark.asyncio
    async def test_close_and_reconnect(self, temp_db_path: str):
        """Test closing and reconnecting to database."""
        db = await create_async_database(temp_db_path)
        
        # Insert data
        await db.wallets.upsert("0xtest")
        await db.close()
        
        # Reconnect
        db2 = await create_async_database(temp_db_path)
        wallet = await db2.wallets.get("0xtest")
        
        assert wallet is not None
        assert wallet['wallet_address'] == "0xtest"
        
        await db2.close()


# ============================================================================
# WALLET REPOSITORY TESTS
# ============================================================================

class TestWalletRepository:
    """Tests for wallet repository operations."""
    
    @pytest.mark.asyncio
    async def test_upsert_wallet(self, async_database: AsyncDatabase):
        """Test inserting a new wallet."""
        wallet_address = "0xabcdef1234567890abcdef1234567890abcdef12"
        
        await async_database.wallets.upsert(wallet_address)
        wallet = await async_database.wallets.get(wallet_address)
        
        assert wallet is not None
        assert wallet['wallet_address'] == wallet_address
        assert wallet['total_trades'] == 0
        assert wallet['win_rate'] == 0
    
    @pytest.mark.asyncio
    async def test_upsert_updates_existing(self, async_database: AsyncDatabase):
        """Test that upsert updates existing wallet's last_seen."""
        wallet_address = "0xupdate_test"
        
        await async_database.wallets.upsert(wallet_address)
        first_wallet = await async_database.wallets.get(wallet_address)
        
        # Wait a bit and upsert again
        await async_database.wallets.upsert(wallet_address)
        second_wallet = await async_database.wallets.get(wallet_address)
        
        # last_seen should be updated
        assert second_wallet['last_seen'] >= first_wallet['last_seen']
    
    @pytest.mark.asyncio
    async def test_get_nonexistent_wallet(self, async_database: AsyncDatabase):
        """Test getting a wallet that doesn't exist."""
        wallet = await async_database.wallets.get("0xnonexistent")
        assert wallet is None
    
    @pytest.mark.asyncio
    async def test_upsert_invalid_address(self, async_database: AsyncDatabase):
        """Test that empty wallet address raises error."""
        with pytest.raises(ValueError, match="non-empty string"):
            await async_database.wallets.upsert("")
    
    @pytest.mark.asyncio
    async def test_mark_tracked(self, async_database: AsyncDatabase):
        """Test marking wallet as tracked."""
        wallet_address = "0xtracked_wallet"
        
        await async_database.wallets.upsert(wallet_address)
        await async_database.wallets.mark_tracked(wallet_address, "High win rate")
        
        wallet = await async_database.wallets.get(wallet_address)
        
        assert wallet['is_tracked'] == 1
        assert wallet['tracking_reason'] == "High win rate"
    
    @pytest.mark.asyncio
    async def test_get_top_performers(self, populated_database: AsyncDatabase):
        """Test getting top performers."""
        db = populated_database
        
        performers = await db.wallets.get_top_performers(
            min_trades=10,
            min_win_rate=0.60,
            limit=10
        )
        
        assert len(performers) >= 1
        # First wallet should be the high performer
        assert performers[0]['win_rate'] >= 0.60
    
    @pytest.mark.asyncio
    async def test_get_top_performers_with_limit(self, populated_database: AsyncDatabase):
        """Test limit parameter works."""
        performers = await populated_database.wallets.get_top_performers(
            min_trades=1,
            min_win_rate=0.0,
            limit=1
        )
        
        assert len(performers) <= 1
    
    @pytest.mark.asyncio
    async def test_get_top_performers_invalid_limit(self, async_database: AsyncDatabase):
        """Test invalid limit raises error."""
        with pytest.raises(ValueError, match="positive integer"):
            await async_database.wallets.get_top_performers(limit=-1)


# ============================================================================
# TRADE REPOSITORY TESTS
# ============================================================================

class TestTradeRepository:
    """Tests for trade repository operations."""
    
    @pytest.mark.asyncio
    async def test_insert_trade(self, async_database: AsyncDatabase, sample_trade_data: Dict):
        """Test inserting a trade."""
        db = async_database
        
        trade_id = await db.trades.insert(**sample_trade_data)
        
        assert trade_id > 0
        
        trades = await db.trades.get_by_wallet(sample_trade_data['wallet_address'])
        assert len(trades) == 1
        assert trades[0]['amount'] == sample_trade_data['amount']
    
    @pytest.mark.asyncio
    async def test_insert_trade_creates_wallet(self, async_database: AsyncDatabase, sample_trade_data: Dict):
        """Test that inserting a trade auto-creates the wallet."""
        db = async_database
        
        wallet_before = await db.wallets.get(sample_trade_data['wallet_address'])
        assert wallet_before is None
        
        await db.trades.insert(**sample_trade_data)
        
        wallet_after = await db.wallets.get(sample_trade_data['wallet_address'])
        assert wallet_after is not None
    
    @pytest.mark.asyncio
    async def test_insert_trade_validation(self, async_database: AsyncDatabase):
        """Test trade validation."""
        db = async_database
        
        # Missing wallet
        with pytest.raises(ValueError, match="wallet_address"):
            await db.trades.insert(
                wallet_address="",
                market_id="market",
                outcome="yes",
                side=TradeSide.BUY,
                amount=100.0,
                price=0.5,
                timestamp=datetime.now(),
            )
        
        # Invalid amount
        with pytest.raises(ValueError, match="amount must be positive"):
            await db.trades.insert(
                wallet_address="0xtest",
                market_id="market",
                outcome="yes",
                side=TradeSide.BUY,
                amount=-100.0,
                price=0.5,
                timestamp=datetime.now(),
            )
        
        # Invalid price
        with pytest.raises(ValueError, match="price must be between"):
            await db.trades.insert(
                wallet_address="0xtest",
                market_id="market",
                outcome="yes",
                side=TradeSide.BUY,
                amount=100.0,
                price=1.5,  # > 1
                timestamp=datetime.now(),
            )
    
    @pytest.mark.asyncio
    async def test_get_trades_by_wallet_with_limit(self, populated_database: AsyncDatabase, high_performer_wallet: str):
        """Test getting trades with limit."""
        trades = await populated_database.trades.get_by_wallet(
            high_performer_wallet,
            limit=5
        )
        
        assert len(trades) == 5
    
    @pytest.mark.asyncio
    async def test_get_pending_trades_for_market(self, populated_database: AsyncDatabase):
        """Test getting pending trades for a market."""
        pending = await populated_database.trades.get_pending_for_market("market_001")
        
        assert len(pending) == 5  # New wallet has 5 pending
        for trade in pending:
            assert trade['result'] == TradeResult.PENDING.value or trade['result'] is None
    
    @pytest.mark.asyncio
    async def test_update_trade_result(self, async_database: AsyncDatabase, sample_trade_data: Dict):
        """Test updating trade result."""
        db = async_database
        
        trade_id = await db.trades.insert(**sample_trade_data)
        
        await db.trades.update_result(trade_id, TradeResult.WIN, 400.0)
        
        trades = await db.trades.get_by_wallet(sample_trade_data['wallet_address'])
        
        assert trades[0]['result'] == TradeResult.WIN.value
        assert trades[0]['profit'] == 400.0
    
    @pytest.mark.asyncio
    async def test_batch_update_results(self, async_database: AsyncDatabase):
        """Test batch updating trade results."""
        db = async_database
        
        # Create multiple trades
        wallet = "0xbatch_test"
        trade_ids = []
        for i in range(5):
            tid = await db.trades.insert(
                wallet_address=wallet,
                market_id="market_batch",
                outcome="yes",
                side=TradeSide.BUY,
                amount=100.0,
                price=0.5,
                timestamp=datetime.now(),
            )
            trade_ids.append(tid)
        
        # Batch update
        updates = [
            (trade_ids[0], TradeResult.WIN.value, 100.0),
            (trade_ids[1], TradeResult.WIN.value, 100.0),
            (trade_ids[2], TradeResult.LOSS.value, -50.0),
        ]
        
        count = await db.trades.batch_update_results(updates)
        
        assert count == 3
    
    @pytest.mark.asyncio
    async def test_get_distinct_pending_market_ids(self, populated_database: AsyncDatabase):
        """Test getting distinct pending market IDs."""
        market_ids = await populated_database.trades.get_distinct_pending_market_ids()
        
        assert "market_001" in market_ids


# ============================================================================
# MARKET REPOSITORY TESTS
# ============================================================================

class TestMarketRepository:
    """Tests for market repository operations."""
    
    @pytest.mark.asyncio
    async def test_upsert_market(self, async_database: AsyncDatabase, sample_market_data: Dict):
        """Test inserting a market."""
        db = async_database
        
        await db.markets.upsert(**sample_market_data)
        
        market = await db.markets.get(sample_market_data['market_id'])
        
        assert market is not None
        assert market['question'] == sample_market_data['question']
        assert market['status'] == MarketStatus.ACTIVE.value
    
    @pytest.mark.asyncio
    async def test_update_resolution(self, async_database: AsyncDatabase, sample_market_data: Dict):
        """Test market resolution."""
        db = async_database
        
        await db.markets.upsert(**sample_market_data)
        await db.markets.update_resolution(sample_market_data['market_id'], "yes")
        
        market = await db.markets.get(sample_market_data['market_id'])
        
        assert market['status'] == MarketStatus.RESOLVED.value
        assert market['winning_outcome'] == "yes"
    
    @pytest.mark.asyncio
    async def test_update_resolution_invalid_outcome(self, async_database: AsyncDatabase, sample_market_data: Dict):
        """Test that invalid outcome raises error."""
        db = async_database
        
        await db.markets.upsert(**sample_market_data)
        
        with pytest.raises(ValueError, match="winning_outcome"):
            await db.markets.update_resolution(sample_market_data['market_id'], "maybe")
    
    @pytest.mark.asyncio
    async def test_get_unresolved(self, populated_database: AsyncDatabase):
        """Test getting unresolved markets."""
        # First, close a market but don't resolve it
        await populated_database.markets.upsert(
            market_id="unresolved_market",
            condition_id="cond",
            question="Unresolved?",
            end_date=datetime.now() - timedelta(days=1),
            status=MarketStatus.CLOSED,
        )
        
        unresolved = await populated_database.markets.get_unresolved()
        
        assert len(unresolved) >= 1
        assert any(m['market_id'] == "unresolved_market" for m in unresolved)


# ============================================================================
# ALERT REPOSITORY TESTS
# ============================================================================

class TestAlertRepository:
    """Tests for alert repository operations."""
    
    @pytest.mark.asyncio
    async def test_insert_alert(self, async_database: AsyncDatabase, sample_alert_data: Dict):
        """Test inserting an alert."""
        db = async_database
        
        # Create wallet and market first
        await db.wallets.upsert(sample_alert_data['wallet_address'])
        await db.markets.upsert(
            market_id=sample_alert_data['market_id'],
            condition_id="cond",
            question="Test?",
            end_date=datetime.now() + timedelta(days=1),
        )
        
        alert_id = await db.alerts.insert(**sample_alert_data)
        
        assert alert_id > 0
        
        unsent = await db.alerts.get_unsent()
        assert len(unsent) == 1
        assert unsent[0]['wallet_win_rate'] == sample_alert_data['wallet_win_rate']
    
    @pytest.mark.asyncio
    async def test_mark_sent(self, async_database: AsyncDatabase, sample_alert_data: Dict):
        """Test marking alert as sent."""
        db = async_database
        
        await db.wallets.upsert(sample_alert_data['wallet_address'])
        await db.markets.upsert(
            market_id=sample_alert_data['market_id'],
            condition_id="cond",
            question="Test?",
            end_date=datetime.now() + timedelta(days=1),
        )
        
        alert_id = await db.alerts.insert(**sample_alert_data)
        
        unsent_before = await db.alerts.get_unsent()
        assert len(unsent_before) == 1
        
        await db.alerts.mark_sent(alert_id)
        
        unsent_after = await db.alerts.get_unsent()
        assert len(unsent_after) == 0
    
    @pytest.mark.asyncio
    async def test_get_unsent_respects_limit(self, async_database: AsyncDatabase):
        """Test that get_unsent respects limit."""
        db = async_database
        
        # Create multiple alerts
        await db.wallets.upsert("0xalert_test")
        await db.markets.upsert(
            market_id="market_alert",
            condition_id="cond",
            question="Test?",
            end_date=datetime.now() + timedelta(days=1),
        )
        
        for i in range(5):
            await db.alerts.insert(
                wallet_address="0xalert_test",
                market_id="market_alert",
                alert_type="test",
                amount=100.0 * i,
                outcome="yes",
                wallet_win_rate=0.7,
                wallet_total_trades=10,
            )
        
        unsent = await db.alerts.get_unsent(limit=3)
        assert len(unsent) == 3


# ============================================================================
# SYSTEM STATS TESTS
# ============================================================================

class TestSystemStats:
    """Tests for system statistics."""
    
    @pytest.mark.asyncio
    async def test_get_system_stats(self, populated_database: AsyncDatabase):
        """Test getting system stats."""
        stats = await populated_database.get_system_stats()
        
        assert 'total_wallets' in stats
        assert 'total_trades' in stats
        assert 'total_markets' in stats
        
        assert stats['total_wallets'] >= 3
        assert stats['total_trades'] >= 30
        assert stats['total_markets'] >= 3
