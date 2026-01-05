"""
Tests for async performance scorer.

Tests cover:
- Advanced metrics calculation
- Composite score calculation
- Top performer identification
- Wallet tracking decisions
- Edge cases with insufficient data
"""
import pytest
from datetime import datetime, timedelta
from typing import Dict, Any

from smart_money_tracker.async_database import AsyncDatabase
from smart_money_tracker.async_scorer import AsyncPerformanceScorer
from smart_money_tracker.constants import (
    TradeResult,
    TradeSide,
    PerformanceThresholds,
    ScoringWeights,
)

from .conftest import create_winning_wallet


# ============================================================================
# METRICS CALCULATION TESTS
# ============================================================================

class TestAdvancedMetrics:
    """Tests for advanced metrics calculation."""
    
    @pytest.mark.asyncio
    async def test_calculate_metrics_high_performer(
        self,
        populated_database: AsyncDatabase,
        high_performer_wallet: str
    ):
        """Test metrics for high performer."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        metrics = await scorer.calculate_advanced_metrics(high_performer_wallet)
        
        assert metrics is not None
        assert metrics['wallet_address'] == high_performer_wallet
        assert metrics['overall_win_rate'] == 0.8  # 16/20
        assert metrics['total_trades'] == 20
        assert metrics['composite_score'] > 0
    
    @pytest.mark.asyncio
    async def test_calculate_metrics_average_performer(
        self,
        populated_database: AsyncDatabase,
        average_performer_wallet: str
    ):
        """Test metrics for average performer."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        metrics = await scorer.calculate_advanced_metrics(average_performer_wallet)
        
        assert metrics is not None
        assert metrics['overall_win_rate'] == 0.5  # 5/10
        assert metrics['composite_score'] < 70  # Should be lower
    
    @pytest.mark.asyncio
    async def test_calculate_metrics_insufficient_data(
        self,
        populated_database: AsyncDatabase,
        new_wallet: str
    ):
        """Test metrics for wallet with only pending trades."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        metrics = await scorer.calculate_advanced_metrics(new_wallet)
        
        assert metrics is not None
        assert metrics['status'] == 'insufficient_data'
        assert metrics['composite_score'] == 0.0
    
    @pytest.mark.asyncio
    async def test_calculate_metrics_nonexistent_wallet(
        self,
        populated_database: AsyncDatabase
    ):
        """Test metrics for non-existent wallet."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        metrics = await scorer.calculate_advanced_metrics("0xnonexistent")
        
        assert metrics == {}
    
    @pytest.mark.asyncio
    async def test_recent_win_rates(
        self,
        populated_database: AsyncDatabase,
        high_performer_wallet: str
    ):
        """Test recent win rate calculations."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        metrics = await scorer.calculate_advanced_metrics(high_performer_wallet)
        
        assert 'recent_10_win_rate' in metrics
        assert 'recent_20_win_rate' in metrics
        assert 0 <= metrics['recent_10_win_rate'] <= 1
        assert 0 <= metrics['recent_20_win_rate'] <= 1
    
    @pytest.mark.asyncio
    async def test_profit_factor_calculation(self, async_database: AsyncDatabase):
        """Test profit factor with controlled data."""
        db = async_database
        
        # Create wallet with known wins/losses
        wallet = "0xprofit_test"
        await create_winning_wallet(db, wallet, num_trades=10, win_rate=0.6)
        
        scorer = AsyncPerformanceScorer(database=db)
        metrics = await scorer.calculate_advanced_metrics(wallet)
        
        assert 'profit_factor' in metrics
        assert metrics['profit_factor'] > 0
    
    @pytest.mark.asyncio
    async def test_consistency_score_range(
        self,
        populated_database: AsyncDatabase,
        high_performer_wallet: str
    ):
        """Test consistency score is in valid range."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        metrics = await scorer.calculate_advanced_metrics(high_performer_wallet)
        
        assert 'consistency_score' in metrics
        assert 0 <= metrics['consistency_score'] <= 1
    
    @pytest.mark.asyncio
    async def test_sharpe_ratio_calculation(
        self,
        populated_database: AsyncDatabase,
        high_performer_wallet: str
    ):
        """Test Sharpe ratio is calculated."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        metrics = await scorer.calculate_advanced_metrics(high_performer_wallet)
        
        assert 'sharpe_ratio' in metrics
        # Sharpe can be negative for poor performers
        assert isinstance(metrics['sharpe_ratio'], float)


# ============================================================================
# COMPOSITE SCORE TESTS
# ============================================================================

class TestCompositeScore:
    """Tests for composite score calculation."""
    
    @pytest.mark.asyncio
    async def test_score_in_range(
        self,
        populated_database: AsyncDatabase,
        high_performer_wallet: str
    ):
        """Test composite score is 0-100."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        metrics = await scorer.calculate_advanced_metrics(high_performer_wallet)
        
        assert 0 <= metrics['composite_score'] <= 100
    
    @pytest.mark.asyncio
    async def test_high_performer_has_high_score(
        self,
        populated_database: AsyncDatabase,
        high_performer_wallet: str,
        average_performer_wallet: str
    ):
        """Test high performer scores higher than average."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        high_metrics = await scorer.calculate_advanced_metrics(high_performer_wallet)
        avg_metrics = await scorer.calculate_advanced_metrics(average_performer_wallet)
        
        assert high_metrics['composite_score'] > avg_metrics['composite_score']
    
    @pytest.mark.asyncio
    async def test_custom_weights(self, async_database: AsyncDatabase):
        """Test custom scoring weights."""
        db = async_database
        
        await create_winning_wallet(db, "0xcustom_weights", num_trades=20, win_rate=0.8)
        
        # Win-rate-heavy weights
        custom_weights = ScoringWeights(
            win_rate=70.0,
            trade_volume=10.0,
            profit_factor=10.0,
            consistency=5.0,
            sharpe_ratio=3.0,
            market_diversity=2.0,
        )
        
        scorer_default = AsyncPerformanceScorer(database=db)
        scorer_custom = AsyncPerformanceScorer(database=db, weights=custom_weights)
        
        default_metrics = await scorer_default.calculate_advanced_metrics("0xcustom_weights")
        custom_metrics = await scorer_custom.calculate_advanced_metrics("0xcustom_weights")
        
        # Different weights should produce different scores
        # (though in this case, high WR might benefit from WR-heavy weights)
        assert default_metrics['composite_score'] != custom_metrics['composite_score']


# ============================================================================
# TOP PERFORMER IDENTIFICATION TESTS
# ============================================================================

class TestTopPerformers:
    """Tests for top performer identification."""
    
    @pytest.mark.asyncio
    async def test_identify_top_performers(self, populated_database: AsyncDatabase):
        """Test identifying top performers."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        performers = await scorer.identify_top_performers(
            min_trades=10,
            min_win_rate=0.6,
            min_composite_score=50.0,
            limit=10
        )
        
        assert len(performers) >= 1
        # Should include high performer
        assert any(
            p['wallet_address'] == "0x1111111111111111111111111111111111111111"
            for p in performers
        )
    
    @pytest.mark.asyncio
    async def test_top_performers_sorted_by_score(self, async_database: AsyncDatabase):
        """Test performers are sorted by composite score."""
        db = async_database
        
        # Create multiple wallets with different win rates
        await create_winning_wallet(db, "0xwallet_90", num_trades=20, win_rate=0.9)
        await create_winning_wallet(db, "0xwallet_70", num_trades=20, win_rate=0.7)
        await create_winning_wallet(db, "0xwallet_60", num_trades=20, win_rate=0.6)
        
        scorer = AsyncPerformanceScorer(database=db)
        performers = await scorer.identify_top_performers(min_trades=10, limit=10)
        
        # Should be sorted by score descending
        for i in range(len(performers) - 1):
            assert performers[i]['composite_score'] >= performers[i + 1]['composite_score']
    
    @pytest.mark.asyncio
    async def test_top_performers_respects_thresholds(self, async_database: AsyncDatabase):
        """Test threshold filtering."""
        db = async_database
        
        await create_winning_wallet(db, "0xhigh", num_trades=20, win_rate=0.8)
        await create_winning_wallet(db, "0xlow", num_trades=20, win_rate=0.4)
        
        scorer = AsyncPerformanceScorer(database=db)
        performers = await scorer.identify_top_performers(
            min_trades=10,
            min_win_rate=0.6,
            limit=10
        )
        
        # Low performer should be excluded
        wallet_addresses = [p['wallet_address'] for p in performers]
        assert "0xhigh" in wallet_addresses
        assert "0xlow" not in wallet_addresses
    
    @pytest.mark.asyncio
    async def test_empty_result_when_no_qualifiers(self, async_database: AsyncDatabase):
        """Test empty result when no wallets qualify."""
        db = async_database
        
        await create_winning_wallet(db, "0xtest", num_trades=5, win_rate=0.4)
        
        scorer = AsyncPerformanceScorer(database=db)
        performers = await scorer.identify_top_performers(
            min_trades=100,  # Too high
            min_win_rate=0.9,
            limit=10
        )
        
        assert performers == []


# ============================================================================
# WALLET TRACKING DECISION TESTS
# ============================================================================

class TestWalletTracking:
    """Tests for wallet tracking decisions."""
    
    @pytest.mark.asyncio
    async def test_should_track_high_performer(
        self,
        populated_database: AsyncDatabase,
        high_performer_wallet: str
    ):
        """Test high performer should be tracked."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        should_track, reason = await scorer.should_track_wallet(high_performer_wallet)
        
        assert should_track is True
        assert reason is not None
        assert len(reason) > 0
    
    @pytest.mark.asyncio
    async def test_should_not_track_insufficient_data(
        self,
        populated_database: AsyncDatabase,
        new_wallet: str
    ):
        """Test wallet with insufficient data should not be tracked."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        should_track, reason = await scorer.should_track_wallet(new_wallet)
        
        assert should_track is False
        assert reason is None
    
    @pytest.mark.asyncio
    async def test_should_not_track_average_performer(
        self,
        populated_database: AsyncDatabase,
        average_performer_wallet: str
    ):
        """Test average performer should not be tracked."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        should_track, reason = await scorer.should_track_wallet(average_performer_wallet)
        
        assert should_track is False
    
    @pytest.mark.asyncio
    async def test_custom_thresholds(self, async_database: AsyncDatabase):
        """Test custom thresholds affect tracking."""
        db = async_database
        
        await create_winning_wallet(db, "0xcustom_threshold", num_trades=15, win_rate=0.65)
        
        # Strict thresholds
        strict = PerformanceThresholds(
            min_trades=20,
            min_win_rate=0.70,
            min_composite_score=80.0,
            min_profit=5000.0,
        )
        
        # Lenient thresholds
        lenient = PerformanceThresholds(
            min_trades=10,
            min_win_rate=0.55,
            min_composite_score=50.0,
            min_profit=100.0,
        )
        
        strict_scorer = AsyncPerformanceScorer(database=db, thresholds=strict)
        lenient_scorer = AsyncPerformanceScorer(database=db, thresholds=lenient)
        
        strict_track, _ = await strict_scorer.should_track_wallet("0xcustom_threshold")
        lenient_track, _ = await lenient_scorer.should_track_wallet("0xcustom_threshold")
        
        assert strict_track is False
        assert lenient_track is True


# ============================================================================
# LEADERBOARD TESTS
# ============================================================================

class TestLeaderboard:
    """Tests for leaderboard generation."""
    
    @pytest.mark.asyncio
    async def test_generate_leaderboard(self, populated_database: AsyncDatabase):
        """Test leaderboard generation."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        leaderboard = await scorer.generate_leaderboard(limit=10)
        
        assert isinstance(leaderboard, list)
        
        if leaderboard:
            assert 'rank' in leaderboard[0]
            assert leaderboard[0]['rank'] == 1
    
    @pytest.mark.asyncio
    async def test_leaderboard_has_rankings(self, async_database: AsyncDatabase):
        """Test leaderboard entries have sequential ranks."""
        db = async_database
        
        for i in range(5):
            await create_winning_wallet(
                db, 
                f"0xleader_{i}", 
                num_trades=20, 
                win_rate=0.7 + (i * 0.02)
            )
        
        scorer = AsyncPerformanceScorer(database=db)
        leaderboard = await scorer.generate_leaderboard(limit=10)
        
        for i, entry in enumerate(leaderboard, 1):
            assert entry['rank'] == i


# ============================================================================
# UPDATE TRACKED WALLETS TESTS
# ============================================================================

class TestUpdateTrackedWallets:
    """Tests for batch wallet tracking updates."""
    
    @pytest.mark.asyncio
    async def test_update_tracked_wallets(self, populated_database: AsyncDatabase):
        """Test updating tracked wallet status."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        newly_tracked = await scorer.update_tracked_wallets()
        
        # At least the high performer should be newly tracked
        assert newly_tracked >= 1
    
    @pytest.mark.asyncio
    async def test_update_tracked_wallets_idempotent(self, populated_database: AsyncDatabase):
        """Test that running twice doesn't double-count."""
        scorer = AsyncPerformanceScorer(database=populated_database)
        
        first_run = await scorer.update_tracked_wallets()
        second_run = await scorer.update_tracked_wallets()
        
        # Second run should track 0 new (all already tracked)
        assert second_run == 0 or second_run < first_run
