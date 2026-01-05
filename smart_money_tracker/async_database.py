"""
Async database layer using aiosqlite.

This module provides fully async database operations that don't block
the event loop, enabling proper concurrent handling of WebSocket messages
and API calls.
"""
import aiosqlite
import json
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any, Union
from contextlib import asynccontextmanager

from .constants import TradeResult, TradeSide, TradeOutcome, MarketStatus
from .interfaces import (
    WalletRepositoryProtocol,
    TradeRepositoryProtocol,
    MarketRepositoryProtocol,
    AlertRepositoryProtocol,
    PerformanceSnapshotRepositoryProtocol,
    DatabaseProtocol,
)


logger = logging.getLogger(__name__)


class AsyncWalletRepository:
    """Async repository for wallet operations."""
    
    def __init__(self, db: 'AsyncDatabase'):
        self._db = db
    
    async def upsert(self, wallet_address: str) -> None:
        """Insert or update wallet record."""
        if not wallet_address or not isinstance(wallet_address, str):
            raise ValueError("wallet_address must be a non-empty string")
        
        now = datetime.now().isoformat()
        async with self._db.connection() as conn:
            await conn.execute("""
                INSERT INTO wallets (wallet_address, first_seen, last_seen)
                VALUES (?, ?, ?)
                ON CONFLICT(wallet_address) DO UPDATE SET
                    last_seen = excluded.last_seen,
                    updated_at = CURRENT_TIMESTAMP
            """, (wallet_address, now, now))
            await conn.commit()
    
    async def get(self, wallet_address: str) -> Optional[Dict[str, Any]]:
        """Get wallet by address."""
        async with self._db.connection() as conn:
            async with conn.execute(
                "SELECT * FROM wallets WHERE wallet_address = ?",
                (wallet_address,)
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None
    
    async def update_stats(self, wallet_address: str) -> None:
        """Recalculate and update wallet statistics."""
        async with self._db.connection() as conn:
            async with conn.execute("""
                SELECT 
                    COUNT(*) as total_trades,
                    SUM(CASE WHEN result = 'win' THEN 1 ELSE 0 END) as total_wins,
                    SUM(CASE WHEN result = 'loss' THEN 1 ELSE 0 END) as total_losses,
                    SUM(CASE WHEN result = 'pending' OR result IS NULL THEN 1 ELSE 0 END) as total_pending,
                    COALESCE(SUM(amount * price), 0) as total_volume,
                    COALESCE(SUM(profit), 0) as total_profit,
                    COALESCE(AVG(amount * price), 0) as avg_position_size
                FROM trades
                WHERE wallet_address = ?
            """, (wallet_address,)) as cursor:
                stats = await cursor.fetchone()
            
            if stats and stats['total_trades'] > 0:
                total_wins = stats['total_wins'] or 0
                total_losses = stats['total_losses'] or 0
                resolved_trades = total_wins + total_losses
                win_rate = total_wins / resolved_trades if resolved_trades > 0 else 0.0
                
                await conn.execute("""
                    UPDATE wallets SET
                        total_trades = ?,
                        total_wins = ?,
                        total_losses = ?,
                        total_pending = ?,
                        total_volume = ?,
                        total_profit = ?,
                        win_rate = ?,
                        avg_position_size = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE wallet_address = ?
                """, (
                    stats['total_trades'],
                    total_wins,
                    total_losses,
                    stats['total_pending'] or 0,
                    stats['total_volume'],
                    stats['total_profit'],
                    win_rate,
                    stats['avg_position_size'],
                    wallet_address
                ))
                await conn.commit()
    
    async def get_top_performers(
        self, 
        min_trades: int = 10, 
        min_win_rate: float = 0.6,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get wallets with high win rates."""
        if not isinstance(min_trades, int) or min_trades < 0:
            raise ValueError("min_trades must be a non-negative integer")
        if not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        
        async with self._db.connection() as conn:
            async with conn.execute("""
                SELECT * FROM wallets
                WHERE (total_trades - total_pending) >= ?
                  AND win_rate >= ?
                ORDER BY win_rate DESC, total_profit DESC
                LIMIT ?
            """, (min_trades, min_win_rate, limit)) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
    
    async def mark_tracked(self, wallet_address: str, reason: str) -> None:
        """Mark wallet as actively tracked."""
        async with self._db.connection() as conn:
            await conn.execute("""
                UPDATE wallets SET
                    is_tracked = 1,
                    tracking_reason = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE wallet_address = ?
            """, (reason, wallet_address))
            await conn.commit()


class AsyncTradeRepository:
    """Async repository for trade operations."""
    
    def __init__(self, db: 'AsyncDatabase'):
        self._db = db
    
    async def insert(
        self,
        wallet_address: str,
        market_id: str,
        outcome: Union[str, TradeOutcome],
        side: Union[str, TradeSide],
        amount: float,
        price: float,
        timestamp: datetime,
        transaction_hash: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> int:
        """Insert a new trade."""
        # Input validation
        if not wallet_address:
            raise ValueError("wallet_address is required")
        if not market_id:
            raise ValueError("market_id is required")
        if amount <= 0:
            raise ValueError("amount must be positive")
        if not 0 <= price <= 1:
            raise ValueError("price must be between 0 and 1")
        
        # Normalize values
        outcome_str = outcome.value if isinstance(outcome, TradeOutcome) else outcome.lower()
        side_str = side.value if isinstance(side, TradeSide) else side.lower()
        timestamp_str = timestamp.isoformat() if isinstance(timestamp, datetime) else timestamp
        
        if outcome_str not in ('yes', 'no'):
            raise ValueError(f"outcome must be 'yes' or 'no', got '{outcome_str}'")
        if side_str not in ('buy', 'sell'):
            raise ValueError(f"side must be 'buy' or 'sell', got '{side_str}'")
        
        async with self._db.connection() as conn:
            # Ensure wallet exists
            await self._db.wallets.upsert(wallet_address)
            
            cursor = await conn.execute("""
                INSERT INTO trades (
                    wallet_address, market_id, outcome, side, amount, price,
                    timestamp, transaction_hash, result, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                wallet_address, market_id, outcome_str, side_str, amount, price,
                timestamp_str, transaction_hash, TradeResult.PENDING.value,
                json.dumps(metadata) if metadata else None
            ))
            
            trade_id = cursor.lastrowid
            await conn.commit()
            
            # Update wallet stats
            await self._db.wallets.update_stats(wallet_address)
            
            return trade_id
    
    async def get_by_wallet(
        self, 
        wallet_address: str, 
        limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Get trades for a wallet."""
        if limit is not None and (not isinstance(limit, int) or limit <= 0):
            raise ValueError("limit must be a positive integer")
        
        async with self._db.connection() as conn:
            if limit is not None:
                async with conn.execute("""
                    SELECT * FROM trades
                    WHERE wallet_address = ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                """, (wallet_address, limit)) as cursor:
                    rows = await cursor.fetchall()
            else:
                async with conn.execute("""
                    SELECT * FROM trades
                    WHERE wallet_address = ?
                    ORDER BY timestamp DESC
                """, (wallet_address,)) as cursor:
                    rows = await cursor.fetchall()
            
            return [dict(row) for row in rows]
    
    async def get_pending_for_market(self, market_id: str) -> List[Dict[str, Any]]:
        """Get pending trades for a market."""
        async with self._db.connection() as conn:
            async with conn.execute("""
                SELECT * FROM trades
                WHERE market_id = ? AND (result = ? OR result IS NULL)
            """, (market_id, TradeResult.PENDING.value)) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
    
    async def update_result(self, trade_id: int, result: Union[str, TradeResult], profit: float) -> None:
        """Update trade result."""
        result_str = result.value if isinstance(result, TradeResult) else result.lower()
        
        if result_str not in ('win', 'loss'):
            raise ValueError(f"result must be 'win' or 'loss', got '{result_str}'")
        
        async with self._db.connection() as conn:
            await conn.execute("""
                UPDATE trades SET result = ?, profit = ? WHERE id = ?
            """, (result_str, profit, trade_id))
            await conn.commit()
    
    async def batch_update_results(self, updates: List[tuple]) -> int:
        """Batch update trade results."""
        if not updates:
            return 0
        
        async with self._db.connection() as conn:
            await conn.executemany("""
                UPDATE trades SET result = ?, profit = ? WHERE id = ?
            """, [(result, profit, trade_id) for trade_id, result, profit in updates])
            await conn.commit()
            return len(updates)
    
    async def get_distinct_pending_market_ids(self) -> List[str]:
        """Get market IDs with pending trades."""
        async with self._db.connection() as conn:
            async with conn.execute("""
                SELECT DISTINCT market_id FROM trades
                WHERE result = ? OR result IS NULL
            """, (TradeResult.PENDING.value,)) as cursor:
                rows = await cursor.fetchall()
                return [row['market_id'] for row in rows]


class AsyncMarketRepository:
    """Async repository for market operations."""
    
    def __init__(self, db: 'AsyncDatabase'):
        self._db = db
    
    async def upsert(
        self,
        market_id: str,
        condition_id: str,
        question: str,
        end_date: datetime,
        status: Union[str, MarketStatus] = MarketStatus.ACTIVE,
        volume: Optional[float] = None,
        metadata: Optional[Dict] = None
    ) -> None:
        """Insert or update market."""
        status_str = status.value if isinstance(status, MarketStatus) else status.lower()
        end_date_str = end_date.isoformat() if isinstance(end_date, datetime) else end_date
        
        async with self._db.connection() as conn:
            await conn.execute("""
                INSERT INTO markets (market_id, condition_id, question, end_date, status, volume, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(market_id) DO UPDATE SET
                    condition_id = excluded.condition_id,
                    question = excluded.question,
                    end_date = excluded.end_date,
                    status = excluded.status,
                    volume = excluded.volume,
                    metadata = excluded.metadata,
                    updated_at = CURRENT_TIMESTAMP
            """, (
                market_id, condition_id, question, end_date_str, status_str,
                volume, json.dumps(metadata) if metadata else None
            ))
            await conn.commit()
    
    async def get(self, market_id: str) -> Optional[Dict[str, Any]]:
        """Get market by ID."""
        async with self._db.connection() as conn:
            async with conn.execute(
                "SELECT * FROM markets WHERE market_id = ?",
                (market_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None
    
    async def update_resolution(self, market_id: str, winning_outcome: str) -> None:
        """Mark market as resolved."""
        if winning_outcome not in ('yes', 'no', 'invalid'):
            raise ValueError(f"winning_outcome must be 'yes', 'no', or 'invalid'")
        
        async with self._db.connection() as conn:
            await conn.execute("""
                UPDATE markets SET
                    status = ?,
                    winning_outcome = ?,
                    resolution_date = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE market_id = ?
            """, (MarketStatus.RESOLVED.value, winning_outcome, market_id))
            await conn.commit()
    
    async def get_unresolved(self) -> List[Dict[str, Any]]:
        """Get unresolved markets."""
        async with self._db.connection() as conn:
            async with conn.execute("""
                SELECT * FROM markets
                WHERE status = ? AND winning_outcome IS NULL
            """, (MarketStatus.CLOSED.value,)) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]


class AsyncAlertRepository:
    """Async repository for alert operations."""
    
    def __init__(self, db: 'AsyncDatabase'):
        self._db = db
    
    async def insert(
        self,
        wallet_address: str,
        market_id: str,
        alert_type: str,
        amount: float,
        outcome: str,
        wallet_win_rate: float,
        wallet_total_trades: int,
        metadata: Optional[Dict] = None
    ) -> int:
        """Insert a new alert."""
        async with self._db.connection() as conn:
            cursor = await conn.execute("""
                INSERT INTO alerts (
                    wallet_address, market_id, alert_type, amount, outcome,
                    wallet_win_rate, wallet_total_trades, timestamp, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                wallet_address, market_id, alert_type, amount, outcome,
                wallet_win_rate, wallet_total_trades, datetime.now().isoformat(),
                json.dumps(metadata) if metadata else None
            ))
            
            alert_id = cursor.lastrowid
            await conn.commit()
            return alert_id
    
    async def mark_sent(self, alert_id: int) -> None:
        """Mark alert as sent."""
        async with self._db.connection() as conn:
            await conn.execute("UPDATE alerts SET sent = 1 WHERE id = ?", (alert_id,))
            await conn.commit()
    
    async def get_unsent(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get unsent alerts."""
        if not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        
        async with self._db.connection() as conn:
            async with conn.execute("""
                SELECT * FROM alerts
                WHERE sent = 0
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,)) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]


class AsyncPerformanceSnapshotRepository:
    """Async repository for performance snapshot operations."""
    
    def __init__(self, db: 'AsyncDatabase'):
        self._db = db
    
    async def create(self, wallet_address: str) -> None:
        """Create a performance snapshot."""
        wallet = await self._db.wallets.get(wallet_address)
        if not wallet:
            return
        
        trades = await self._db.trades.get_by_wallet(wallet_address, limit=20)
        recent_10_resolved = [
            t for t in trades[:10] 
            if t['result'] in (TradeResult.WIN.value, TradeResult.LOSS.value)
        ]
        recent_20_resolved = [
            t for t in trades 
            if t['result'] in (TradeResult.WIN.value, TradeResult.LOSS.value)
        ]
        
        recent_10_win_rate = (
            sum(1 for t in recent_10_resolved if t['result'] == TradeResult.WIN.value) / len(recent_10_resolved)
            if recent_10_resolved else 0.0
        )
        
        recent_20_win_rate = (
            sum(1 for t in recent_20_resolved if t['result'] == TradeResult.WIN.value) / len(recent_20_resolved)
            if recent_20_resolved else 0.0
        )
        
        async with self._db.connection() as conn:
            await conn.execute("""
                INSERT INTO performance_snapshots (
                    wallet_address, snapshot_date, total_trades, win_rate,
                    total_profit, avg_position_size, recent_10_win_rate, recent_20_win_rate
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                wallet_address, datetime.now().isoformat(), wallet['total_trades'],
                wallet['win_rate'], wallet['total_profit'], wallet['avg_position_size'],
                recent_10_win_rate, recent_20_win_rate
            ))
            await conn.commit()


class AsyncDatabase:
    """
    Async database manager with repository pattern.
    
    Provides fully async database operations using aiosqlite.
    Implements the DatabaseProtocol interface.
    """
    
    def __init__(self, db_path: str = "smart_money.db"):
        self.db_path = db_path
        self._connection: Optional[aiosqlite.Connection] = None
        
        # Initialize repositories
        self._wallets = AsyncWalletRepository(self)
        self._trades = AsyncTradeRepository(self)
        self._markets = AsyncMarketRepository(self)
        self._alerts = AsyncAlertRepository(self)
        self._snapshots = AsyncPerformanceSnapshotRepository(self)
    
    @property
    def wallets(self) -> AsyncWalletRepository:
        return self._wallets
    
    @property
    def trades(self) -> AsyncTradeRepository:
        return self._trades
    
    @property
    def markets(self) -> AsyncMarketRepository:
        return self._markets
    
    @property
    def alerts(self) -> AsyncAlertRepository:
        return self._alerts
    
    @property
    def snapshots(self) -> AsyncPerformanceSnapshotRepository:
        return self._snapshots
    
    async def connect(self) -> None:
        """Open database connection and initialize schema."""
        if self._connection is not None:
            return
        
        self._connection = await aiosqlite.connect(self.db_path)
        self._connection.row_factory = aiosqlite.Row
        await self._connection.execute("PRAGMA foreign_keys = ON")
        await self._initialize_schema()
        logger.info(f"Connected to async database: {self.db_path}")
    
    async def close(self) -> None:
        """Close database connection."""
        if self._connection is not None:
            await self._connection.close()
            self._connection = None
            logger.info("Closed async database connection")
    
    @asynccontextmanager
    async def connection(self):
        """
        Get a database connection.
        
        For simple operations, returns the shared connection.
        For complex transactions, creates a new connection.
        """
        if self._connection is None:
            await self.connect()
        
        yield self._connection
    
    async def _initialize_schema(self) -> None:
        """Create database schema if not exists."""
        schema_statements = [
            # Markets table
            """
            CREATE TABLE IF NOT EXISTS markets (
                market_id TEXT PRIMARY KEY,
                condition_id TEXT,
                question TEXT,
                end_date TIMESTAMP,
                status TEXT CHECK(status IN ('active', 'closed', 'resolved')),
                winning_outcome TEXT CHECK(winning_outcome IN ('yes', 'no', 'invalid') OR winning_outcome IS NULL),
                resolution_date TIMESTAMP,
                volume REAL,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """,
            
            # Wallets table
            """
            CREATE TABLE IF NOT EXISTS wallets (
                wallet_address TEXT PRIMARY KEY,
                total_trades INTEGER DEFAULT 0,
                total_wins INTEGER DEFAULT 0,
                total_losses INTEGER DEFAULT 0,
                total_pending INTEGER DEFAULT 0,
                total_volume REAL DEFAULT 0,
                total_profit REAL DEFAULT 0,
                win_rate REAL DEFAULT 0,
                avg_position_size REAL DEFAULT 0,
                first_seen TIMESTAMP,
                last_seen TIMESTAMP,
                is_tracked BOOLEAN DEFAULT 0,
                tracking_reason TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """,
            
            # Trades table
            """
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                wallet_address TEXT NOT NULL,
                market_id TEXT NOT NULL,
                outcome TEXT NOT NULL CHECK(outcome IN ('yes', 'no')),
                side TEXT NOT NULL CHECK(side IN ('buy', 'sell')),
                amount REAL NOT NULL CHECK(amount > 0),
                price REAL NOT NULL CHECK(price >= 0 AND price <= 1),
                timestamp TIMESTAMP NOT NULL,
                transaction_hash TEXT,
                result TEXT CHECK(result IN ('win', 'loss', 'pending') OR result IS NULL),
                profit REAL,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (wallet_address) REFERENCES wallets(wallet_address),
                FOREIGN KEY (market_id) REFERENCES markets(market_id)
            )
            """,
            
            # Performance snapshots
            """
            CREATE TABLE IF NOT EXISTS performance_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                wallet_address TEXT NOT NULL,
                snapshot_date TIMESTAMP NOT NULL,
                total_trades INTEGER,
                win_rate REAL,
                total_profit REAL,
                avg_position_size REAL,
                recent_10_win_rate REAL,
                recent_20_win_rate REAL,
                metadata TEXT,
                FOREIGN KEY (wallet_address) REFERENCES wallets(wallet_address)
            )
            """,
            
            # Alerts table
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                wallet_address TEXT NOT NULL,
                market_id TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                amount REAL,
                outcome TEXT,
                wallet_win_rate REAL,
                wallet_total_trades INTEGER,
                timestamp TIMESTAMP NOT NULL,
                sent BOOLEAN DEFAULT 0,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (wallet_address) REFERENCES wallets(wallet_address),
                FOREIGN KEY (market_id) REFERENCES markets(market_id)
            )
            """,
        ]
        
        index_statements = [
            "CREATE INDEX IF NOT EXISTS idx_trades_wallet ON trades(wallet_address, timestamp DESC)",
            "CREATE INDEX IF NOT EXISTS idx_trades_market ON trades(market_id, timestamp DESC)",
            "CREATE INDEX IF NOT EXISTS idx_trades_result ON trades(result)",
            "CREATE INDEX IF NOT EXISTS idx_wallets_tracked ON wallets(is_tracked, win_rate DESC)",
            "CREATE INDEX IF NOT EXISTS idx_markets_status ON markets(status, end_date)",
            "CREATE INDEX IF NOT EXISTS idx_alerts_sent ON alerts(sent, timestamp DESC)",
        ]
        
        async with self.connection() as conn:
            for stmt in schema_statements:
                await conn.execute(stmt)
            
            for idx in index_statements:
                await conn.execute(idx)
            
            await conn.commit()
    
    async def get_system_stats(self) -> Dict[str, int]:
        """Get system-wide statistics."""
        stats = {}
        
        async with self.connection() as conn:
            queries = [
                ("total_wallets", "SELECT COUNT(*) FROM wallets"),
                ("tracked_wallets", "SELECT COUNT(*) FROM wallets WHERE is_tracked = 1"),
                ("total_trades", "SELECT COUNT(*) FROM trades"),
                ("pending_trades", "SELECT COUNT(*) FROM trades WHERE result = 'pending'"),
                ("total_markets", "SELECT COUNT(*) FROM markets"),
                ("active_markets", "SELECT COUNT(*) FROM markets WHERE status = 'active'"),
                ("unsent_alerts", "SELECT COUNT(*) FROM alerts WHERE sent = 0"),
                ("total_alerts_sent", "SELECT COUNT(*) FROM alerts WHERE sent = 1"),
            ]
            
            for name, query in queries:
                async with conn.execute(query) as cursor:
                    row = await cursor.fetchone()
                    stats[name] = row[0] if row else 0
        
        return stats


# Factory function for easy creation
async def create_async_database(db_path: str = "smart_money.db") -> AsyncDatabase:
    """
    Create and initialize an async database instance.
    
    Args:
        db_path: Path to SQLite database
    
    Returns:
        Initialized AsyncDatabase instance
    """
    db = AsyncDatabase(db_path)
    await db.connect()
    return db
