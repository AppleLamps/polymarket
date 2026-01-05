"""
Pytest configuration and shared fixtures.

Provides reusable test fixtures for all test modules.
"""
import asyncio
import pytest
import tempfile
import os
from datetime import datetime, timedelta
from typing import AsyncGenerator, Generator, Dict, Any, List
from unittest.mock import AsyncMock, MagicMock

# Add parent to path for imports
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from smart_money_tracker.async_database import AsyncDatabase, create_async_database
from smart_money_tracker.async_scorer import AsyncPerformanceScorer
from smart_money_tracker.async_components import (
    AsyncAlertSystem,
    AsyncTradeListener,
    AsyncMarketResolver,
)
from smart_money_tracker.constants import (
    TradeResult,
    TradeSide,
    TradeOutcome,
    MarketStatus,
    PerformanceThresholds,
    DEFAULT_THRESHOLDS,
)


# ============================================================================
# PYTEST CONFIGURATION
# ============================================================================

@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ============================================================================
# DATABASE FIXTURES
# ============================================================================

@pytest.fixture
async def temp_db_path() -> AsyncGenerator[str, None]:
    """Create a temporary database path."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name
    
    yield db_path
    
    # Cleanup
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.fixture
async def async_database(temp_db_path: str) -> AsyncGenerator[AsyncDatabase, None]:
    """Create and cleanup an async database."""
    db = await create_async_database(temp_db_path)
    yield db
    await db.close()


@pytest.fixture
async def populated_database(async_database: AsyncDatabase) -> AsyncDatabase:
    """Database pre-populated with test data."""
    db = async_database
    
    # Create test wallets
    test_wallets = [
        "0x1111111111111111111111111111111111111111",
        "0x2222222222222222222222222222222222222222",
        "0x3333333333333333333333333333333333333333",
        "0x4444444444444444444444444444444444444444",
    ]
    
    for wallet in test_wallets:
        await db.wallets.upsert(wallet)
    
    # Create test markets
    test_markets = [
        {
            "market_id": "market_001",
            "condition_id": "cond_001",
            "question": "Will BTC reach $100k by 2025?",
            "end_date": datetime.now() + timedelta(days=30),
            "status": MarketStatus.ACTIVE,
            "volume": 500000.0,
        },
        {
            "market_id": "market_002",
            "condition_id": "cond_002",
            "question": "Will ETH flip BTC?",
            "end_date": datetime.now() + timedelta(days=60),
            "status": MarketStatus.ACTIVE,
            "volume": 250000.0,
        },
        {
            "market_id": "market_003",
            "condition_id": "cond_003",
            "question": "Resolved test market",
            "end_date": datetime.now() - timedelta(days=5),
            "status": MarketStatus.RESOLVED,
            "volume": 100000.0,
        },
    ]
    
    for market in test_markets:
        await db.markets.upsert(**market)
    
    # Update resolved market
    await db.markets.update_resolution("market_003", "yes")
    
    # Create trades for wallets
    # Wallet 1: High performer (80% win rate)
    for i in range(20):
        is_win = i < 16  # 16 wins, 4 losses
        await db.trades.insert(
            wallet_address=test_wallets[0],
            market_id="market_003",
            outcome="yes" if is_win else "no",
            side=TradeSide.BUY,
            amount=1000.0 + i * 100,
            price=0.6,
            timestamp=datetime.now() - timedelta(days=i),
        )
        # Manually set result for resolved trades
        trade_id = i + 1
        result = TradeResult.WIN if is_win else TradeResult.LOSS
        profit = 400.0 if is_win else -600.0
        await db.trades.update_result(trade_id, result, profit)
    
    # Update wallet stats
    await db.wallets.update_stats(test_wallets[0])
    
    # Wallet 2: Average performer (50% win rate)
    for i in range(10):
        is_win = i < 5
        await db.trades.insert(
            wallet_address=test_wallets[1],
            market_id="market_003",
            outcome="yes",
            side=TradeSide.BUY,
            amount=500.0,
            price=0.5,
            timestamp=datetime.now() - timedelta(days=i),
        )
        trade_id = 20 + i + 1
        result = TradeResult.WIN if is_win else TradeResult.LOSS
        profit = 500.0 if is_win else -500.0
        await db.trades.update_result(trade_id, result, profit)
    
    await db.wallets.update_stats(test_wallets[1])
    
    # Wallet 3: New wallet with pending trades
    for i in range(5):
        await db.trades.insert(
            wallet_address=test_wallets[2],
            market_id="market_001",
            outcome="yes",
            side=TradeSide.BUY,
            amount=2000.0,
            price=0.65,
            timestamp=datetime.now() - timedelta(hours=i),
        )
    
    await db.wallets.update_stats(test_wallets[2])
    
    return db


# ============================================================================
# COMPONENT FIXTURES
# ============================================================================

@pytest.fixture
async def performance_scorer(populated_database: AsyncDatabase) -> AsyncPerformanceScorer:
    """Create a performance scorer with populated database."""
    return AsyncPerformanceScorer(database=populated_database)


@pytest.fixture
async def alert_system(async_database: AsyncDatabase) -> AsyncAlertSystem:
    """Create an alert system."""
    return AsyncAlertSystem(database=async_database)


@pytest.fixture
def mock_notification_handler() -> AsyncMock:
    """Create a mock notification handler."""
    return AsyncMock(return_value=None)


# ============================================================================
# DATA FIXTURES
# ============================================================================

@pytest.fixture
def sample_trade_data() -> Dict[str, Any]:
    """Sample trade data for testing."""
    return {
        "wallet_address": "0xabcdef1234567890abcdef1234567890abcdef12",
        "market_id": "test_market_123",
        "outcome": "yes",
        "side": TradeSide.BUY,
        "amount": 1000.0,
        "price": 0.65,
        "timestamp": datetime.now(),
        "transaction_hash": "0xtxhash123",
        "metadata": {"source": "test"},
    }


@pytest.fixture
def sample_market_data() -> Dict[str, Any]:
    """Sample market data for testing."""
    return {
        "market_id": "test_market_456",
        "condition_id": "condition_456",
        "question": "Test market question?",
        "end_date": datetime.now() + timedelta(days=7),
        "status": MarketStatus.ACTIVE,
        "volume": 100000.0,
        "metadata": {"tags": ["test"]},
    }


@pytest.fixture
def sample_alert_data() -> Dict[str, Any]:
    """Sample alert data for testing."""
    return {
        "wallet_address": "0xabcdef1234567890abcdef1234567890abcdef12",
        "market_id": "test_market_123",
        "alert_type": "high_performer_entry",
        "amount": 5000.0,
        "outcome": "yes",
        "wallet_win_rate": 0.75,
        "wallet_total_trades": 20,
        "metadata": {"composite_score": 78.5},
    }


@pytest.fixture
def high_performer_wallet() -> str:
    """Address of high-performing wallet in populated_database."""
    return "0x1111111111111111111111111111111111111111"


@pytest.fixture
def average_performer_wallet() -> str:
    """Address of average-performing wallet in populated_database."""
    return "0x2222222222222222222222222222222222222222"


@pytest.fixture
def new_wallet() -> str:
    """Address of new wallet with pending trades."""
    return "0x3333333333333333333333333333333333333333"


# ============================================================================
# MOCK API RESPONSES
# ============================================================================

@pytest.fixture
def mock_gamma_api_response() -> Dict[str, Any]:
    """Mock response from Gamma API."""
    return {
        "id": "event_123",
        "title": "Test Event",
        "markets": [
            {
                "id": "market_123",
                "question": "Test market?",
                "conditionId": "cond_123",
                "clobTokenIds": ["token_yes", "token_no"],
                "outcomePrices": ["0.65", "0.35"],
                "volume": "100000",
                "closed": False,
            }
        ],
        "tags": [{"label": "crypto"}],
    }


@pytest.fixture
def mock_resolved_market_response() -> Dict[str, Any]:
    """Mock response for a resolved market."""
    return {
        "id": "market_resolved",
        "question": "Resolved market?",
        "closed": True,
        "outcomePrices": ["1.0", "0.0"],  # YES won
    }


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def create_mock_websocket_message(
    market_id: str = "market_001",
    maker_address: str = "0xmaker",
    taker_address: str = "0xtaker",
    size: float = 1000.0,
    price: float = 0.65,
    side: str = "BUY",
    outcome: str = "yes",
) -> Dict[str, Any]:
    """Create a mock WebSocket trade message."""
    return {
        "event_type": "trade",
        "trade": {
            "market": market_id,
            "maker_address": maker_address,
            "taker_address": taker_address,
            "size": str(size),
            "price": str(price),
            "side": side,
            "outcome": outcome,
            "timestamp": datetime.now().isoformat(),
            "transaction_hash": "0xtxhash",
        }
    }


async def create_winning_wallet(
    db: AsyncDatabase,
    wallet_address: str,
    num_trades: int = 20,
    win_rate: float = 0.75,
) -> None:
    """Helper to create a winning wallet in the database."""
    await db.wallets.upsert(wallet_address)
    
    num_wins = int(num_trades * win_rate)
    
    for i in range(num_trades):
        is_win = i < num_wins
        
        trade_id = await db.trades.insert(
            wallet_address=wallet_address,
            market_id=f"market_{i % 5}",
            outcome="yes",
            side=TradeSide.BUY,
            amount=1000.0,
            price=0.6,
            timestamp=datetime.now() - timedelta(days=i),
        )
        
        result = TradeResult.WIN if is_win else TradeResult.LOSS
        profit = 400.0 if is_win else -600.0
        await db.trades.update_result(trade_id, result, profit)
    
    await db.wallets.update_stats(wallet_address)
