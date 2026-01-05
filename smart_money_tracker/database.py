"""
Database module for Smart Money Tracker.
Tracks wallets, trades, market resolutions, and performance metrics.

FIXED ISSUES:
- SQL injection vulnerability in LIMIT clause
- Nested connection deadlock (methods now accept optional connection parameter)
- Proper transaction handling
"""
import sqlite3
from datetime import datetime
from typing import Optional, List, Dict, Any, Union
from contextlib import contextmanager
import json
import logging

from .constants import TradeResult, TradeSide, TradeOutcome, MarketStatus


logger = logging.getLogger(__name__)


class Database:
    """
    Manages all database operations for the Smart Money Tracker.
    
    Connection Handling:
    - External callers use methods without passing a connection (auto-managed)
    - Internal calls pass the connection to avoid nested connection deadlocks
    """
    
    def __init__(self, db_path: str = "smart_money.db"):
        self.db_path = db_path
        self._initialize_database()
    
    @contextmanager
    def get_connection(self):
        """
        Context manager for database connections.
        
        Yields:
            sqlite3.Connection with row_factory set to sqlite3.Row
        """
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        # Enable foreign key constraints
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Database error, rolling back: {e}")
            raise
        finally:
            conn.close()
    
    def _get_cursor(self, conn: Optional[sqlite3.Connection]) -> tuple:
        """
        Get a cursor, creating a connection if needed.
        
        Returns:
            (cursor, connection, should_close) tuple
        """
        if conn is not None:
            return conn.cursor(), conn, False
        else:
            new_conn = sqlite3.connect(self.db_path, timeout=30.0)
            new_conn.row_factory = sqlite3.Row
            return new_conn.cursor(), new_conn, True
    
    def _initialize_database(self) -> None:
        """Create all necessary tables with proper indexes."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # Markets table - tracks all markets we're monitoring
            cursor.execute("""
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
            """)
            
            # Wallets table - tracks wallet metadata and aggregate stats
            cursor.execute("""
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
            """)
            
            # Trades table - every trade we observe
            cursor.execute("""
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
            """)
            
            # Performance snapshots - historical performance tracking
            cursor.execute("""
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
            """)
            
            # Alerts table - track alerts we've sent to avoid duplicates
            cursor.execute("""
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
            """)
            
            # Create indexes for performance
            indexes = [
                "CREATE INDEX IF NOT EXISTS idx_trades_wallet ON trades(wallet_address, timestamp DESC)",
                "CREATE INDEX IF NOT EXISTS idx_trades_market ON trades(market_id, timestamp DESC)",
                "CREATE INDEX IF NOT EXISTS idx_trades_result ON trades(result)",
                "CREATE INDEX IF NOT EXISTS idx_wallets_tracked ON wallets(is_tracked, win_rate DESC)",
                "CREATE INDEX IF NOT EXISTS idx_markets_status ON markets(status, end_date)",
                "CREATE INDEX IF NOT EXISTS idx_alerts_sent ON alerts(sent, timestamp DESC)",
            ]
            
            for idx_sql in indexes:
                cursor.execute(idx_sql)
    
    # ==================== WALLET OPERATIONS ====================
    
    def upsert_wallet(self, wallet_address: str, 
                     conn: Optional[sqlite3.Connection] = None) -> None:
        """
        Insert or update wallet record.
        
        Args:
            wallet_address: The wallet address
            conn: Optional existing connection (to avoid nested connections)
        """
        if not wallet_address or not isinstance(wallet_address, str):
            raise ValueError("wallet_address must be a non-empty string")
        
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            now = datetime.now().isoformat()
            cursor.execute("""
                INSERT INTO wallets (wallet_address, first_seen, last_seen)
                VALUES (?, ?, ?)
                ON CONFLICT(wallet_address) DO UPDATE SET
                    last_seen = excluded.last_seen,
                    updated_at = CURRENT_TIMESTAMP
            """, (wallet_address, now, now))
            
            if should_close:
                connection.commit()
        finally:
            if should_close:
                connection.close()
    
    def get_wallet(self, wallet_address: str,
                  conn: Optional[sqlite3.Connection] = None) -> Optional[Dict[str, Any]]:
        """Get wallet information."""
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute(
                "SELECT * FROM wallets WHERE wallet_address = ?", 
                (wallet_address,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None
        finally:
            if should_close:
                connection.close()
    
    def update_wallet_stats(self, wallet_address: str,
                           conn: Optional[sqlite3.Connection] = None) -> None:
        """
        Recalculate and update all wallet statistics.
        
        This performs the calculation in a single query to avoid
        multiple round-trips to the database.
        """
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            # Calculate aggregate stats from trades in a single query
            cursor.execute("""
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
            """, (wallet_address,))
            
            stats = cursor.fetchone()
            
            if stats and stats['total_trades'] > 0:
                total_wins = stats['total_wins'] or 0
                total_losses = stats['total_losses'] or 0
                resolved_trades = total_wins + total_losses
                win_rate = total_wins / resolved_trades if resolved_trades > 0 else 0.0
                
                cursor.execute("""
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
            
            if should_close:
                connection.commit()
        finally:
            if should_close:
                connection.close()
    
    def get_top_performers(self, min_trades: int = 10, min_win_rate: float = 0.6, 
                          limit: int = 50,
                          conn: Optional[sqlite3.Connection] = None) -> List[Dict[str, Any]]:
        """
        Get wallets with high win rates and sufficient trade history.
        
        Args:
            min_trades: Minimum number of resolved trades
            min_win_rate: Minimum win rate (0.0-1.0)
            limit: Maximum number of results (MUST be a positive integer)
        """
        # Input validation - prevents SQL injection and ensures valid parameters
        if not isinstance(min_trades, int) or min_trades < 0:
            raise ValueError("min_trades must be a non-negative integer")
        if not isinstance(min_win_rate, (int, float)) or not 0 <= min_win_rate <= 1:
            raise ValueError("min_win_rate must be a float between 0 and 1")
        if not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            # Use parameterized query for LIMIT to prevent SQL injection
            cursor.execute("""
                SELECT * FROM wallets
                WHERE (total_trades - total_pending) >= ?
                  AND win_rate >= ?
                ORDER BY win_rate DESC, total_profit DESC
                LIMIT ?
            """, (min_trades, min_win_rate, limit))
            
            return [dict(row) for row in cursor.fetchall()]
        finally:
            if should_close:
                connection.close()
    
    def mark_wallet_tracked(self, wallet_address: str, reason: str,
                           conn: Optional[sqlite3.Connection] = None) -> None:
        """Mark a wallet as being actively tracked."""
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("""
                UPDATE wallets SET
                    is_tracked = 1,
                    tracking_reason = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE wallet_address = ?
            """, (reason, wallet_address))
            
            if should_close:
                connection.commit()
        finally:
            if should_close:
                connection.close()
    
    # ==================== TRADE OPERATIONS ====================
    
    def insert_trade(self, wallet_address: str, market_id: str, 
                    outcome: Union[str, TradeOutcome], side: Union[str, TradeSide],
                    amount: float, price: float, timestamp: datetime,
                    transaction_hash: Optional[str] = None, 
                    metadata: Optional[Dict] = None,
                    conn: Optional[sqlite3.Connection] = None) -> int:
        """
        Insert a new trade.
        
        Args:
            wallet_address: Trader's wallet address
            market_id: Market identifier
            outcome: 'yes' or 'no' (or TradeOutcome enum)
            side: 'buy' or 'sell' (or TradeSide enum)
            amount: Trade amount (must be positive)
            price: Trade price (must be between 0 and 1)
            timestamp: When the trade occurred
            transaction_hash: Optional blockchain transaction hash
            metadata: Optional additional data
            conn: Optional existing connection
        
        Returns:
            The ID of the inserted trade
        
        Raises:
            ValueError: If input validation fails
        """
        # Input validation
        if not wallet_address:
            raise ValueError("wallet_address is required")
        if not market_id:
            raise ValueError("market_id is required")
        if amount <= 0:
            raise ValueError("amount must be positive")
        if not 0 <= price <= 1:
            raise ValueError("price must be between 0 and 1")
        
        # Normalize enum values to strings
        outcome_str = outcome.value if isinstance(outcome, TradeOutcome) else outcome.lower()
        side_str = side.value if isinstance(side, TradeSide) else side.lower()
        
        if outcome_str not in ('yes', 'no'):
            raise ValueError(f"outcome must be 'yes' or 'no', got '{outcome_str}'")
        if side_str not in ('buy', 'sell'):
            raise ValueError(f"side must be 'buy' or 'sell', got '{side_str}'")
        
        # Convert timestamp to ISO format string for SQLite
        timestamp_str = timestamp.isoformat() if isinstance(timestamp, datetime) else timestamp
        
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            # Ensure wallet exists (using same connection to avoid deadlock)
            self.upsert_wallet(wallet_address, conn=connection)
            
            cursor.execute("""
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
            
            # Update wallet stats (using same connection)
            self.update_wallet_stats(wallet_address, conn=connection)
            
            if should_close:
                connection.commit()
            
            return trade_id
        finally:
            if should_close:
                connection.close()
    
    def get_wallet_trades(self, wallet_address: str, limit: Optional[int] = None,
                         conn: Optional[sqlite3.Connection] = None) -> List[Dict[str, Any]]:
        """
        Get all trades for a wallet.
        
        Args:
            wallet_address: The wallet address
            limit: Optional maximum number of trades to return (must be positive if provided)
        """
        # Validate limit if provided
        if limit is not None:
            if not isinstance(limit, int) or limit <= 0:
                raise ValueError("limit must be a positive integer")
        
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            if limit is not None:
                # Parameterized LIMIT - no SQL injection possible
                cursor.execute("""
                    SELECT * FROM trades
                    WHERE wallet_address = ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                """, (wallet_address, limit))
            else:
                cursor.execute("""
                    SELECT * FROM trades
                    WHERE wallet_address = ?
                    ORDER BY timestamp DESC
                """, (wallet_address,))
            
            return [dict(row) for row in cursor.fetchall()]
        finally:
            if should_close:
                connection.close()
    
    def get_pending_trades_for_market(self, market_id: str,
                                     conn: Optional[sqlite3.Connection] = None) -> List[Dict[str, Any]]:
        """Get all pending trades for a specific market."""
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("""
                SELECT * FROM trades
                WHERE market_id = ? AND (result = ? OR result IS NULL)
            """, (market_id, TradeResult.PENDING.value))
            
            return [dict(row) for row in cursor.fetchall()]
        finally:
            if should_close:
                connection.close()
    
    def update_trade_result(self, trade_id: int, result: Union[str, TradeResult], 
                           profit: float,
                           conn: Optional[sqlite3.Connection] = None) -> None:
        """
        Update the result of a trade after market resolution.
        
        Args:
            trade_id: The trade ID
            result: 'win' or 'loss' (or TradeResult enum)
            profit: The profit/loss amount (negative for loss)
        """
        result_str = result.value if isinstance(result, TradeResult) else result.lower()
        
        if result_str not in ('win', 'loss'):
            raise ValueError(f"result must be 'win' or 'loss', got '{result_str}'")
        
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("""
                UPDATE trades SET
                    result = ?,
                    profit = ?
                WHERE id = ?
            """, (result_str, profit, trade_id))
            
            if should_close:
                connection.commit()
        finally:
            if should_close:
                connection.close()
    
    # ==================== MARKET OPERATIONS ====================
    
    def upsert_market(self, market_id: str, condition_id: str, question: str,
                     end_date: datetime, status: Union[str, MarketStatus] = MarketStatus.ACTIVE,
                     volume: Optional[float] = None,
                     metadata: Optional[Dict] = None,
                     conn: Optional[sqlite3.Connection] = None) -> None:
        """Insert or update market information."""
        status_str = status.value if isinstance(status, MarketStatus) else status.lower()
        end_date_str = end_date.isoformat() if isinstance(end_date, datetime) else end_date
        
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("""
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
            
            if should_close:
                connection.commit()
        finally:
            if should_close:
                connection.close()
    
    def get_market(self, market_id: str,
                  conn: Optional[sqlite3.Connection] = None) -> Optional[Dict[str, Any]]:
        """Get market information."""
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("SELECT * FROM markets WHERE market_id = ?", (market_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
        finally:
            if should_close:
                connection.close()
    
    def update_market_resolution(self, market_id: str, winning_outcome: str,
                                conn: Optional[sqlite3.Connection] = None) -> None:
        """Mark a market as resolved with the winning outcome."""
        if winning_outcome not in ('yes', 'no', 'invalid'):
            raise ValueError(f"winning_outcome must be 'yes', 'no', or 'invalid', got '{winning_outcome}'")
        
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("""
                UPDATE markets SET
                    status = ?,
                    winning_outcome = ?,
                    resolution_date = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE market_id = ?
            """, (MarketStatus.RESOLVED.value, winning_outcome, market_id))
            
            if should_close:
                connection.commit()
        finally:
            if should_close:
                connection.close()
    
    def get_unresolved_markets(self,
                              conn: Optional[sqlite3.Connection] = None) -> List[Dict[str, Any]]:
        """Get all markets that are closed but not yet resolved."""
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("""
                SELECT * FROM markets
                WHERE status = ? AND winning_outcome IS NULL
            """, (MarketStatus.CLOSED.value,))
            
            return [dict(row) for row in cursor.fetchall()]
        finally:
            if should_close:
                connection.close()
    
    # ==================== ALERT OPERATIONS ====================
    
    def insert_alert(self, wallet_address: str, market_id: str, alert_type: str,
                    amount: float, outcome: str, wallet_win_rate: float,
                    wallet_total_trades: int, metadata: Optional[Dict] = None,
                    conn: Optional[sqlite3.Connection] = None) -> int:
        """Insert a new alert."""
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("""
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
            
            if should_close:
                connection.commit()
            
            return alert_id
        finally:
            if should_close:
                connection.close()
    
    def mark_alert_sent(self, alert_id: int,
                       conn: Optional[sqlite3.Connection] = None) -> None:
        """Mark an alert as sent."""
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("UPDATE alerts SET sent = 1 WHERE id = ?", (alert_id,))
            
            if should_close:
                connection.commit()
        finally:
            if should_close:
                connection.close()
    
    def get_unsent_alerts(self, limit: int = 100,
                         conn: Optional[sqlite3.Connection] = None) -> List[Dict[str, Any]]:
        """Get all unsent alerts."""
        if not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("""
                SELECT * FROM alerts
                WHERE sent = 0
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))
            
            return [dict(row) for row in cursor.fetchall()]
        finally:
            if should_close:
                connection.close()
    
    # ==================== PERFORMANCE SNAPSHOTS ====================
    
    def create_performance_snapshot(self, wallet_address: str,
                                   conn: Optional[sqlite3.Connection] = None) -> None:
        """Create a performance snapshot for a wallet."""
        # Use a single connection for all operations
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            wallet = self.get_wallet(wallet_address, conn=connection)
            if not wallet:
                return
            
            # Get recent trades using same connection
            recent_trades = self.get_wallet_trades(wallet_address, limit=20, conn=connection)
            recent_10_resolved = [t for t in recent_trades[:10] 
                                 if t['result'] in (TradeResult.WIN.value, TradeResult.LOSS.value)]
            recent_20_resolved = [t for t in recent_trades 
                                 if t['result'] in (TradeResult.WIN.value, TradeResult.LOSS.value)]
            
            recent_10_win_rate = (
                sum(1 for t in recent_10_resolved if t['result'] == TradeResult.WIN.value) / len(recent_10_resolved)
                if recent_10_resolved else 0.0
            )
            
            recent_20_win_rate = (
                sum(1 for t in recent_20_resolved if t['result'] == TradeResult.WIN.value) / len(recent_20_resolved)
                if recent_20_resolved else 0.0
            )
            
            cursor.execute("""
                INSERT INTO performance_snapshots (
                    wallet_address, snapshot_date, total_trades, win_rate,
                    total_profit, avg_position_size, recent_10_win_rate, recent_20_win_rate
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                wallet_address, datetime.now().isoformat(), wallet['total_trades'],
                wallet['win_rate'], wallet['total_profit'], wallet['avg_position_size'],
                recent_10_win_rate, recent_20_win_rate
            ))
            
            if should_close:
                connection.commit()
        finally:
            if should_close:
                connection.close()
    
    # ==================== ANALYTICS ====================
    
    def get_wallet_performance_summary(self, wallet_address: str,
                                       conn: Optional[sqlite3.Connection] = None) -> Dict[str, Any]:
        """Get comprehensive performance summary for a wallet."""
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            wallet = self.get_wallet(wallet_address, conn=connection)
            if not wallet:
                return {}
            
            recent_trades = self.get_wallet_trades(wallet_address, limit=20, conn=connection)
            recent_resolved = [t for t in recent_trades 
                              if t['result'] in (TradeResult.WIN.value, TradeResult.LOSS.value)]
            
            recent_10_count = min(10, len(recent_resolved))
            recent_10_win_rate = (
                sum(1 for t in recent_resolved[:10] if t['result'] == TradeResult.WIN.value) / recent_10_count
                if recent_10_count > 0 else 0.0
            )
            
            return {
                'wallet_address': wallet_address,
                'total_trades': wallet['total_trades'],
                'win_rate': wallet['win_rate'],
                'total_profit': wallet['total_profit'],
                'avg_position_size': wallet['avg_position_size'],
                'recent_10_win_rate': recent_10_win_rate,
                'total_wins': wallet['total_wins'],
                'total_losses': wallet['total_losses'],
                'total_pending': wallet['total_pending'],
                'is_tracked': wallet['is_tracked'],
                'tracking_reason': wallet['tracking_reason']
            }
        finally:
            if should_close:
                connection.close()
    
    # ==================== BATCH OPERATIONS ====================
    
    def batch_update_trade_results(self, updates: List[tuple],
                                   conn: Optional[sqlite3.Connection] = None) -> int:
        """
        Batch update trade results for efficiency.
        
        Args:
            updates: List of (trade_id, result, profit) tuples
        
        Returns:
            Number of trades updated
        """
        if not updates:
            return 0
        
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.executemany("""
                UPDATE trades SET result = ?, profit = ? WHERE id = ?
            """, [(result, profit, trade_id) for trade_id, result, profit in updates])
            
            count = cursor.rowcount
            
            if should_close:
                connection.commit()
            
            return count
        finally:
            if should_close:
                connection.close()
    
    def get_distinct_pending_market_ids(self,
                                        conn: Optional[sqlite3.Connection] = None) -> List[str]:
        """Get distinct market IDs with pending trades."""
        cursor, connection, should_close = self._get_cursor(conn)
        try:
            cursor.execute("""
                SELECT DISTINCT market_id FROM trades
                WHERE result = ? OR result IS NULL
            """, (TradeResult.PENDING.value,))
            
            return [row['market_id'] for row in cursor.fetchall()]
        finally:
            if should_close:
                connection.close()
