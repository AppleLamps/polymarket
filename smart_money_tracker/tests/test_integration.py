"""
Integration tests for the complete async tracker system.

Tests cover:
- Full tracker lifecycle
- Component coordination
- Error recovery
- System statistics
"""
import pytest
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Any, List
from unittest.mock import AsyncMock, MagicMock, patch

from smart_money_tracker.async_tracker import (
    AsyncSmartMoneyTracker,
    create_tracker,
    console_notification_handler,
)
from smart_money_tracker.async_database import AsyncDatabase
from smart_money_tracker.constants import PerformanceThresholds


# ============================================================================
# TRACKER INITIALIZATION TESTS
# ============================================================================

class TestAsyncTrackerInit:
    """Tests for tracker initialization."""
    
    @pytest.mark.asyncio
    async def test_create_tracker_factory(self, temp_db_path: str):
        """Test factory function creates tracker."""
        tracker = await create_tracker(
            db_path=temp_db_path,
            min_trade_size=100.0
        )
        
        assert tracker is not None
        assert tracker.min_trade_size == 100.0
        assert tracker.db_path == temp_db_path
    
    @pytest.mark.asyncio
    async def test_tracker_custom_thresholds(self, temp_db_path: str):
        """Test tracker with custom thresholds."""
        custom_thresholds = PerformanceThresholds(
            min_trades=5,
            min_win_rate=0.55,
        )
        
        tracker = AsyncSmartMoneyTracker(
            db_path=temp_db_path,
            thresholds=custom_thresholds,
        )
        
        assert tracker.thresholds.min_trades == 5
        assert tracker.thresholds.min_win_rate == 0.55
    
    @pytest.mark.asyncio
    async def test_tracker_initialization(self, temp_db_path: str):
        """Test that _initialize_components creates all components."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        
        # Before init
        assert tracker.database is None
        assert tracker.scorer is None
        
        # Initialize
        await tracker._initialize_components()
        
        # After init
        assert tracker.database is not None
        assert tracker.scorer is not None
        assert tracker.alert_system is not None
        assert tracker.trade_listener is not None
        assert tracker.market_resolver is not None
        
        # Cleanup
        await tracker.database.close()


# ============================================================================
# TRACKER LIFECYCLE TESTS
# ============================================================================

class TestAsyncTrackerLifecycle:
    """Tests for tracker start/stop lifecycle."""
    
    @pytest.mark.asyncio
    async def test_stop_without_start(self, temp_db_path: str):
        """Test stopping tracker that wasn't started."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        
        # Should not raise
        await tracker.stop()
    
    @pytest.mark.asyncio
    async def test_add_notification_handler_before_init(self, temp_db_path: str):
        """Test adding handler before initialization logs warning."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        
        handler = AsyncMock()
        
        # Should not raise, just log warning
        tracker.add_notification_handler(handler)
    
    @pytest.mark.asyncio
    async def test_add_notification_handler_after_init(self, temp_db_path: str):
        """Test adding handler after initialization."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        await tracker._initialize_components()
        
        handler = AsyncMock()
        tracker.add_notification_handler(handler)
        
        assert len(tracker.alert_system.notification_handlers) == 1
        
        await tracker.database.close()
    
    @pytest.mark.asyncio
    async def test_get_status_not_initialized(self, temp_db_path: str):
        """Test get_status before initialization."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        
        status = await tracker.get_status()
        
        assert status['status'] == 'not_initialized'
    
    @pytest.mark.asyncio
    async def test_get_status_after_init(self, temp_db_path: str):
        """Test get_status after initialization."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        await tracker._initialize_components()
        
        status = await tracker.get_status()
        
        assert status['status'] == 'stopped'
        assert 'database' in status
        
        await tracker.database.close()


# ============================================================================
# LEADERBOARD AND ANALYSIS TESTS
# ============================================================================

class TestTrackerAnalysis:
    """Tests for tracker analysis features."""
    
    @pytest.mark.asyncio
    async def test_get_leaderboard_empty(self, temp_db_path: str):
        """Test leaderboard with empty database."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        await tracker._initialize_components()
        
        leaderboard = await tracker.get_leaderboard()
        
        assert leaderboard == []
        
        await tracker.database.close()
    
    @pytest.mark.asyncio
    async def test_get_leaderboard_not_initialized(self, temp_db_path: str):
        """Test leaderboard before initialization."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        
        leaderboard = await tracker.get_leaderboard()
        
        assert leaderboard == []
    
    @pytest.mark.asyncio
    async def test_analyze_wallet_not_initialized(self, temp_db_path: str):
        """Test wallet analysis before initialization."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        
        analysis = await tracker.analyze_wallet("0xtest")
        
        assert analysis == {}
    
    @pytest.mark.asyncio
    async def test_analyze_wallet(self, temp_db_path: str):
        """Test wallet analysis."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        await tracker._initialize_components()
        
        # Create a wallet with trades
        from .conftest import create_winning_wallet
        await create_winning_wallet(
            tracker.database,
            "0xanalysis_test",
            num_trades=20,
            win_rate=0.75
        )
        
        analysis = await tracker.analyze_wallet("0xanalysis_test")
        
        assert analysis is not None
        assert 'composite_score' in analysis
        assert 'overall_win_rate' in analysis
        
        await tracker.database.close()


# ============================================================================
# CONSOLE HANDLER TESTS
# ============================================================================

class TestConsoleHandler:
    """Tests for console notification handler."""
    
    @pytest.mark.asyncio
    async def test_console_handler_formats_output(self, capsys):
        """Test console handler output format."""
        alert_data = {
            "wallet_address": "0x1234567890abcdef1234567890abcdef12345678",
            "market_question": "Will BTC reach $100k?",
            "outcome": "yes",
            "amount": 5000.0,
            "wallet_win_rate": 0.75,
        }
        
        await console_notification_handler(alert_data)
        
        captured = capsys.readouterr()
        
        assert "SMART MONEY ALERT" in captured.out
        assert "0x12345678" in captured.out  # Truncated wallet
        assert "YES" in captured.out
        assert "5,000" in captured.out
        assert "75.0%" in captured.out


# ============================================================================
# ERROR HANDLING TESTS
# ============================================================================

class TestTrackerErrorHandling:
    """Tests for error handling in tracker."""
    
    @pytest.mark.asyncio
    async def test_graceful_shutdown_on_error(self, temp_db_path: str):
        """Test that errors don't prevent shutdown."""
        tracker = AsyncSmartMoneyTracker(db_path=temp_db_path)
        await tracker._initialize_components()
        
        # Simulate running
        tracker._running = True
        
        # Stop should work even if components have issues
        await tracker.stop()
        
        assert tracker._running is False


# ============================================================================
# COMPLETE WORKFLOW TESTS
# ============================================================================

class TestCompleteWorkflow:
    """Tests for complete tracker workflows."""
    
    @pytest.mark.asyncio
    async def test_data_persistence(self, temp_db_path: str):
        """Test that data persists across tracker instances."""
        # First instance - create data
        tracker1 = AsyncSmartMoneyTracker(db_path=temp_db_path)
        await tracker1._initialize_components()
        
        await tracker1.database.wallets.upsert("0xpersistence_test")
        
        await tracker1.database.close()
        
        # Second instance - verify data
        tracker2 = AsyncSmartMoneyTracker(db_path=temp_db_path)
        await tracker2._initialize_components()
        
        wallet = await tracker2.database.wallets.get("0xpersistence_test")
        
        assert wallet is not None
        
        await tracker2.database.close()
    
    @pytest.mark.asyncio
    async def test_configuration_affects_behavior(self, temp_db_path: str):
        """Test that configuration affects tracker behavior."""
        from .conftest import create_winning_wallet
        
        # Strict thresholds
        strict_thresholds = PerformanceThresholds(
            min_trades=50,
            min_win_rate=0.90,
        )
        
        tracker = AsyncSmartMoneyTracker(
            db_path=temp_db_path,
            thresholds=strict_thresholds,
        )
        await tracker._initialize_components()
        
        # Create a moderately good wallet
        await create_winning_wallet(
            tracker.database,
            "0xmoderate",
            num_trades=20,
            win_rate=0.75
        )
        
        # Should not appear in leaderboard due to strict thresholds
        leaderboard = await tracker.get_leaderboard()
        
        # The wallet doesn't meet the 50 trade minimum
        wallet_in_board = any(
            w.get('wallet_address') == "0xmoderate" 
            for w in leaderboard
        )
        assert wallet_in_board is False
        
        await tracker.database.close()
