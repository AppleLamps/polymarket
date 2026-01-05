"""
Async performance scoring engine for wallet analysis.

This module provides fully async performance calculations that work
with the async database layer.
"""
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta

from .async_database import AsyncDatabase
from .constants import (
    TradeResult,
    PerformanceThresholds,
    ScoringWeights,
    ScoringNormalization,
    DEFAULT_THRESHOLDS,
    DEFAULT_SCORING_WEIGHTS,
    DEFAULT_SCORING_NORMALIZATION,
)
from .performance_scorer import safe_parse_timestamp, safe_divide


logger = logging.getLogger(__name__)


class AsyncPerformanceScorer:
    """
    Async performance scorer that works with AsyncDatabase.
    
    Calculates wallet performance metrics without blocking the event loop.
    """
    
    def __init__(
        self,
        database: AsyncDatabase,
        thresholds: Optional[PerformanceThresholds] = None,
        weights: Optional[ScoringWeights] = None,
        normalization: Optional[ScoringNormalization] = None
    ):
        self.database = database
        self.thresholds = thresholds or DEFAULT_THRESHOLDS
        self.weights = weights or DEFAULT_SCORING_WEIGHTS
        self.norm = normalization or DEFAULT_SCORING_NORMALIZATION
    
    async def calculate_advanced_metrics(self, wallet_address: str) -> Dict[str, Any]:
        """Calculate advanced performance metrics for a wallet."""
        wallet = await self.database.wallets.get(wallet_address)
        if not wallet:
            return {}
        
        trades = await self.database.trades.get_by_wallet(wallet_address)
        resolved_trades = [
            t for t in trades
            if t['result'] in (TradeResult.WIN.value, TradeResult.LOSS.value)
        ]
        
        if not resolved_trades:
            return {
                'wallet_address': wallet_address,
                'composite_score': 0.0,
                'status': 'insufficient_data',
                'total_trades': 0
            }
        
        # 1. Win Rate Metrics
        total_resolved = len(resolved_trades)
        wins = sum(1 for t in resolved_trades if t['result'] == TradeResult.WIN.value)
        overall_win_rate = safe_divide(wins, total_resolved, 0.0)
        
        # Recent win rates
        recent_10 = resolved_trades[:10]
        recent_20 = resolved_trades[:20]
        
        recent_10_wins = sum(1 for t in recent_10 if t['result'] == TradeResult.WIN.value)
        recent_20_wins = sum(1 for t in recent_20 if t['result'] == TradeResult.WIN.value)
        
        recent_10_win_rate = safe_divide(recent_10_wins, len(recent_10), 0.0)
        recent_20_win_rate = safe_divide(recent_20_wins, len(recent_20), 0.0)
        
        # 2. Profit Metrics
        total_profit = wallet.get('total_profit', 0) or 0
        avg_profit_per_trade = safe_divide(total_profit, total_resolved, 0.0)
        
        gross_profit = sum(
            t.get('profit', 0) or 0
            for t in resolved_trades
            if (t.get('profit') or 0) > 0
        )
        gross_loss = abs(sum(
            t.get('profit', 0) or 0
            for t in resolved_trades
            if (t.get('profit') or 0) < 0
        ))
        profit_factor = safe_divide(
            gross_profit, gross_loss,
            float('inf') if gross_loss == 0 and gross_profit > 0 else 0.0
        )
        
        # 3. Consistency Score
        consistency_score = self._calculate_consistency(resolved_trades)
        
        # 4. Market Diversity
        unique_markets = len(set(t.get('market_id') for t in trades if t.get('market_id')))
        
        # 5. Position Size
        avg_position_size = wallet.get('avg_position_size', 0) or 0
        
        # 6. Time-based metrics
        now = datetime.now()
        recent_7d_trades = []
        recent_30d_trades = []
        
        for t in resolved_trades:
            parsed_ts = safe_parse_timestamp(t.get('timestamp'))
            if parsed_ts:
                if parsed_ts.tzinfo is not None:
                    parsed_ts = parsed_ts.replace(tzinfo=None)
                
                days_ago = (now - parsed_ts).days
                if days_ago <= 7:
                    recent_7d_trades.append(t)
                if days_ago <= 30:
                    recent_30d_trades.append(t)
        
        win_rate_7d = None
        if recent_7d_trades:
            wins_7d = sum(1 for t in recent_7d_trades if t['result'] == TradeResult.WIN.value)
            win_rate_7d = safe_divide(wins_7d, len(recent_7d_trades), 0.0)
        
        win_rate_30d = None
        if recent_30d_trades:
            wins_30d = sum(1 for t in recent_30d_trades if t['result'] == TradeResult.WIN.value)
            win_rate_30d = safe_divide(wins_30d, len(recent_30d_trades), 0.0)
        
        # 7. Sharpe Ratio
        sharpe_ratio = self._calculate_sharpe_ratio(resolved_trades)
        
        # 8. Composite Score
        composite_score = self._calculate_composite_score(
            overall_win_rate=overall_win_rate,
            recent_10_win_rate=recent_10_win_rate,
            total_trades=total_resolved,
            profit_factor=profit_factor,
            consistency_score=consistency_score,
            sharpe_ratio=sharpe_ratio,
            unique_markets=unique_markets
        )
        
        return {
            'wallet_address': wallet_address,
            'composite_score': composite_score,
            'overall_win_rate': overall_win_rate,
            'recent_10_win_rate': recent_10_win_rate,
            'recent_20_win_rate': recent_20_win_rate,
            'win_rate_7d': win_rate_7d,
            'win_rate_30d': win_rate_30d,
            'total_trades': total_resolved,
            'total_profit': total_profit,
            'avg_profit_per_trade': avg_profit_per_trade,
            'profit_factor': profit_factor,
            'consistency_score': consistency_score,
            'sharpe_ratio': sharpe_ratio,
            'unique_markets': unique_markets,
            'avg_position_size': avg_position_size,
            'is_tracked': wallet.get('is_tracked', False)
        }
    
    def _calculate_sharpe_ratio(self, resolved_trades: List[Dict[str, Any]]) -> float:
        """Calculate Sharpe-like ratio."""
        if not resolved_trades:
            return 0.0
        
        returns = []
        for t in resolved_trades:
            profit = t.get('profit')
            amount = t.get('amount')
            price = t.get('price')
            
            if profit is None or amount is None or price is None:
                continue
            if amount <= 0 or price <= 0:
                continue
            
            trade_return = profit / (amount * price)
            returns.append(trade_return)
        
        if len(returns) < 2:
            return 0.0
        
        avg_return = sum(returns) / len(returns)
        variance = sum((r - avg_return) ** 2 for r in returns) / len(returns)
        
        if variance <= 0:
            return 0.0
        
        return_std = variance ** 0.5
        return safe_divide(avg_return, return_std, 0.0)
    
    def _calculate_consistency(self, resolved_trades: List[Dict[str, Any]]) -> float:
        """Calculate consistency score."""
        if len(resolved_trades) < self.norm.min_trades_for_consistency:
            return 0.5
        
        # Longest losing streak
        current_streak = 0
        max_losing_streak = 0
        
        for trade in resolved_trades:
            if trade.get('result') == TradeResult.LOSS.value:
                current_streak += 1
                max_losing_streak = max(max_losing_streak, current_streak)
            else:
                current_streak = 0
        
        # Win rate variance
        chunk_size = self.norm.consistency_chunk_size
        chunks = [
            resolved_trades[i:i+chunk_size]
            for i in range(0, len(resolved_trades), chunk_size)
        ]
        
        chunk_win_rates = []
        for chunk in chunks:
            if len(chunk) >= 3:
                wins = sum(1 for t in chunk if t.get('result') == TradeResult.WIN.value)
                chunk_win_rates.append(safe_divide(wins, len(chunk), 0.0))
        
        if chunk_win_rates:
            avg_chunk_wr = sum(chunk_win_rates) / len(chunk_win_rates)
            variance = sum((wr - avg_chunk_wr) ** 2 for wr in chunk_win_rates) / len(chunk_win_rates)
        else:
            variance = 0.0
        
        streak_penalty = max(0.0, 1.0 - (max_losing_streak / self.norm.max_losing_streak_penalty))
        variance_bonus = max(0.0, 1.0 - (variance * self.norm.variance_multiplier))
        
        return streak_penalty * self.norm.streak_weight + variance_bonus * self.norm.variance_weight
    
    def _calculate_composite_score(
        self,
        overall_win_rate: float,
        recent_10_win_rate: float,
        total_trades: int,
        profit_factor: float,
        consistency_score: float,
        sharpe_ratio: float,
        unique_markets: int
    ) -> float:
        """Calculate composite score (0-100)."""
        # Win rate component
        weighted_win_rate = (
            overall_win_rate * self.weights.overall_win_rate_weight +
            recent_10_win_rate * self.weights.recent_win_rate_weight
        )
        win_rate_score = weighted_win_rate * self.weights.win_rate
        
        # Trade volume
        trade_volume_normalized = min(total_trades / self.norm.max_trades_for_full_score, 1.0)
        trade_volume_score = trade_volume_normalized * self.weights.trade_volume
        
        # Profit factor
        if profit_factor == float('inf'):
            profit_factor_normalized = 1.0
        else:
            profit_factor_normalized = min(profit_factor / self.norm.max_profit_factor, 1.0)
        profit_factor_score = profit_factor_normalized * self.weights.profit_factor
        
        # Consistency
        consistency_score_points = consistency_score * self.weights.consistency
        
        # Sharpe ratio
        clamped_sharpe = max(self.norm.min_sharpe_ratio, min(sharpe_ratio, self.norm.max_sharpe_ratio))
        sharpe_range = self.norm.max_sharpe_ratio - self.norm.min_sharpe_ratio
        sharpe_normalized = (clamped_sharpe - self.norm.min_sharpe_ratio) / sharpe_range if sharpe_range > 0 else 0
        sharpe_score = sharpe_normalized * self.weights.sharpe_ratio
        
        # Diversity
        diversity_normalized = min(unique_markets / self.norm.max_markets_for_full_score, 1.0)
        diversity_score = diversity_normalized * self.weights.market_diversity
        
        return round(
            win_rate_score + trade_volume_score + profit_factor_score +
            consistency_score_points + sharpe_score + diversity_score,
            2
        )
    
    async def identify_top_performers(
        self,
        min_trades: Optional[int] = None,
        min_win_rate: Optional[float] = None,
        min_composite_score: Optional[float] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Identify top performing wallets."""
        min_trades = min_trades if min_trades is not None else self.thresholds.min_trades
        min_win_rate = min_win_rate if min_win_rate is not None else self.thresholds.min_win_rate
        min_composite_score = min_composite_score if min_composite_score is not None else self.thresholds.min_composite_score
        
        wallets = await self.database.wallets.get_top_performers(
            min_trades=min_trades,
            min_win_rate=min_win_rate,
            limit=limit * 3
        )
        
        scored_wallets = []
        for wallet in wallets:
            try:
                metrics = await self.calculate_advanced_metrics(wallet['wallet_address'])
                if metrics.get('composite_score', 0) >= min_composite_score:
                    scored_wallets.append(metrics)
            except Exception as e:
                logger.error(f"Error calculating metrics for {wallet['wallet_address']}: {e}")
        
        scored_wallets.sort(key=lambda x: x.get('composite_score', 0), reverse=True)
        return scored_wallets[:limit]
    
    async def should_track_wallet(self, wallet_address: str) -> Tuple[bool, Optional[str]]:
        """Determine if wallet should be tracked."""
        metrics = await self.calculate_advanced_metrics(wallet_address)
        
        if not metrics or metrics.get('status') == 'insufficient_data':
            return False, None
        
        total_trades = metrics.get('total_trades', 0)
        if total_trades < self.thresholds.min_trades:
            return False, None
        
        reasons = []
        
        overall_win_rate = metrics.get('overall_win_rate', 0)
        if overall_win_rate >= self.thresholds.exceptional_win_rate:
            reasons.append(f"Exceptional win rate: {overall_win_rate:.1%}")
        elif overall_win_rate >= self.thresholds.min_win_rate:
            reasons.append(f"Strong win rate: {overall_win_rate:.1%}")
        
        composite_score = metrics.get('composite_score', 0)
        if composite_score >= self.thresholds.elite_composite_score:
            reasons.append(f"Elite composite score: {composite_score:.1f}/100")
        elif composite_score >= self.thresholds.min_composite_score:
            reasons.append(f"Strong composite score: {composite_score:.1f}/100")
        
        total_profit = metrics.get('total_profit', 0)
        if total_profit >= self.thresholds.high_profit_threshold:
            reasons.append(f"Highly profitable: ${total_profit:,.0f}")
        elif total_profit >= self.thresholds.min_profit:
            reasons.append(f"Profitable: ${total_profit:,.0f}")
        
        recent_10_win_rate = metrics.get('recent_10_win_rate', 0)
        if recent_10_win_rate >= self.thresholds.hot_streak_win_rate:
            reasons.append(f"Hot streak: {recent_10_win_rate:.1%} (last 10)")
        
        consistency_score = metrics.get('consistency_score', 0)
        if consistency_score >= 0.75:
            reasons.append("Very consistent performance")
        
        meets_criteria = (
            composite_score >= self.thresholds.min_composite_score and
            overall_win_rate >= self.thresholds.min_win_rate and
            total_profit >= self.thresholds.min_profit
        )
        
        if meets_criteria and reasons:
            return True, "; ".join(reasons)
        
        return False, None
    
    async def generate_leaderboard(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Generate leaderboard with rankings."""
        top_performers = await self.identify_top_performers(
            min_trades=self.thresholds.min_trades,
            min_win_rate=0.55,
            min_composite_score=50.0,
            limit=limit
        )
        
        for i, performer in enumerate(top_performers, 1):
            performer['rank'] = i
        
        return top_performers
    
    async def update_tracked_wallets(self) -> int:
        """Update tracking status for all wallets."""
        wallets = await self.database.wallets.get_top_performers(
            min_trades=5,
            min_win_rate=0.50,
            limit=1000
        )
        
        newly_tracked = 0
        
        for wallet in wallets:
            try:
                wallet_address = wallet['wallet_address']
                should_track, reason = await self.should_track_wallet(wallet_address)
                
                current_wallet = await self.database.wallets.get(wallet_address)
                if not current_wallet:
                    continue
                
                if should_track and not current_wallet.get('is_tracked'):
                    await self.database.wallets.mark_tracked(wallet_address, reason)
                    logger.info(f"Now tracking wallet {wallet_address[:10]}...: {reason}")
                    newly_tracked += 1
                elif should_track and current_wallet.get('is_tracked'):
                    if current_wallet.get('tracking_reason') != reason:
                        await self.database.wallets.mark_tracked(wallet_address, reason)
            except Exception as e:
                logger.error(f"Error processing wallet {wallet.get('wallet_address', 'unknown')}: {e}")
        
        logger.info(f"Wallet tracking update complete. {newly_tracked} new wallets tracked.")
        return newly_tracked
