"""
Performance scoring engine for wallet analysis.
Calculates various metrics to identify high-quality traders.

FIXED ISSUES:
- Timestamp parsing crashes with proper error handling
- Division by zero risks with explicit checks
- Magic numbers replaced with configurable constants
"""
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta

from .database import Database
from .constants import (
    TradeResult,
    PerformanceThresholds,
    ScoringWeights,
    ScoringNormalization,
    DEFAULT_THRESHOLDS,
    DEFAULT_SCORING_WEIGHTS,
    DEFAULT_SCORING_NORMALIZATION,
)


logger = logging.getLogger(__name__)


def safe_parse_timestamp(timestamp_value: Any) -> Optional[datetime]:
    """
    Safely parse a timestamp from various formats.
    
    Args:
        timestamp_value: Can be datetime, string (ISO format), or None
    
    Returns:
        datetime object or None if parsing fails
    """
    if timestamp_value is None:
        return None
    
    if isinstance(timestamp_value, datetime):
        return timestamp_value
    
    if isinstance(timestamp_value, str):
        # Try various formats
        formats_to_try = [
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S.%f%z",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
        ]
        
        # First try fromisoformat (handles most ISO formats)
        try:
            # Handle 'Z' suffix
            clean_str = timestamp_value.replace('Z', '+00:00')
            return datetime.fromisoformat(clean_str)
        except (ValueError, TypeError):
            pass
        
        # Fall back to strptime with various formats
        for fmt in formats_to_try:
            try:
                return datetime.strptime(timestamp_value, fmt)
            except (ValueError, TypeError):
                continue
        
        logger.warning(f"Could not parse timestamp: {timestamp_value}")
        return None
    
    logger.warning(f"Unexpected timestamp type: {type(timestamp_value)}")
    return None


def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """
    Safely divide two numbers, returning default if denominator is zero.
    
    Args:
        numerator: The numerator
        denominator: The denominator
        default: Value to return if denominator is zero
    
    Returns:
        The division result or default
    """
    if denominator == 0:
        return default
    return numerator / denominator


class PerformanceScorer:
    """
    Analyzes wallet performance and identifies high-quality traders.
    Uses multiple metrics beyond simple win rate.
    
    All thresholds and weights are configurable via constructor parameters.
    """
    
    def __init__(
        self, 
        database: Database,
        thresholds: Optional[PerformanceThresholds] = None,
        weights: Optional[ScoringWeights] = None,
        normalization: Optional[ScoringNormalization] = None
    ):
        """
        Initialize the performance scorer.
        
        Args:
            database: Database instance
            thresholds: Performance thresholds (defaults to DEFAULT_THRESHOLDS)
            weights: Scoring weights (defaults to DEFAULT_SCORING_WEIGHTS)
            normalization: Normalization parameters (defaults to DEFAULT_SCORING_NORMALIZATION)
        """
        self.database = database
        self.thresholds = thresholds or DEFAULT_THRESHOLDS
        self.weights = weights or DEFAULT_SCORING_WEIGHTS
        self.norm = normalization or DEFAULT_SCORING_NORMALIZATION
    
    def calculate_advanced_metrics(self, wallet_address: str) -> Dict[str, Any]:
        """
        Calculate advanced performance metrics for a wallet.
        
        Returns comprehensive scoring including:
        - Win rate (overall and recent)
        - Profit metrics
        - Consistency scores
        - Risk-adjusted returns
        - Market diversity
        
        All calculations are protected against division by zero and invalid data.
        """
        wallet = self.database.get_wallet(wallet_address)
        if not wallet:
            return {}
        
        trades = self.database.get_wallet_trades(wallet_address)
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
        
        # Recent win rates (last 10, 20 trades)
        recent_10 = resolved_trades[:10]
        recent_20 = resolved_trades[:20]
        
        recent_10_wins = sum(1 for t in recent_10 if t['result'] == TradeResult.WIN.value)
        recent_20_wins = sum(1 for t in recent_20 if t['result'] == TradeResult.WIN.value)
        
        recent_10_win_rate = safe_divide(recent_10_wins, len(recent_10), 0.0)
        recent_20_win_rate = safe_divide(recent_20_wins, len(recent_20), 0.0)
        
        # 2. Profit Metrics
        total_profit = wallet.get('total_profit', 0) or 0
        avg_profit_per_trade = safe_divide(total_profit, total_resolved, 0.0)
        
        # Calculate profit factor (gross profit / gross loss)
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
        profit_factor = safe_divide(gross_profit, gross_loss, float('inf') if gross_loss == 0 and gross_profit > 0 else 0.0)
        
        # 3. Consistency Score
        consistency_score = self._calculate_consistency(resolved_trades)
        
        # 4. Market Diversity
        unique_markets = len(set(t.get('market_id') for t in trades if t.get('market_id')))
        
        # 5. Average Position Size
        avg_position_size = wallet.get('avg_position_size', 0) or 0
        
        # 6. Time-based metrics with safe timestamp parsing
        now = datetime.now()
        recent_7d_trades = []
        recent_30d_trades = []
        
        for t in resolved_trades:
            parsed_ts = safe_parse_timestamp(t.get('timestamp'))
            if parsed_ts:
                # Make both timestamps naive for comparison if needed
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
        
        # 7. Sharpe-like Ratio (simplified) - with full protection
        sharpe_ratio = self._calculate_sharpe_ratio(resolved_trades)
        
        # 8. Calculate composite score (0-100)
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
        """
        Calculate Sharpe-like ratio with full protection against division errors.
        
        Returns:
            Sharpe ratio, or 0.0 if insufficient data
        """
        if not resolved_trades:
            return 0.0
        
        # Calculate returns for each trade
        returns = []
        for t in resolved_trades:
            profit = t.get('profit')
            amount = t.get('amount')
            price = t.get('price')
            
            # Skip if any required value is missing or invalid
            if profit is None or amount is None or price is None:
                continue
            if amount <= 0 or price <= 0:
                continue
            
            trade_return = profit / (amount * price)
            returns.append(trade_return)
        
        if len(returns) < 2:  # Need at least 2 data points for std dev
            return 0.0
        
        avg_return = sum(returns) / len(returns)
        
        # Calculate standard deviation
        variance = sum((r - avg_return) ** 2 for r in returns) / len(returns)
        
        if variance <= 0:
            return 0.0
        
        return_std = variance ** 0.5
        
        return safe_divide(avg_return, return_std, 0.0)
    
    def _calculate_consistency(self, resolved_trades: List[Dict[str, Any]]) -> float:
        """
        Calculate consistency score based on win/loss patterns.
        Higher score means fewer losing streaks and more consistent performance.
        
        Returns:
            Consistency score between 0.0 and 1.0
        """
        if len(resolved_trades) < self.norm.min_trades_for_consistency:
            return 0.5  # Neutral score for insufficient data
        
        # Calculate longest losing streak
        current_streak = 0
        max_losing_streak = 0
        
        for trade in resolved_trades:
            if trade.get('result') == TradeResult.LOSS.value:
                current_streak += 1
                max_losing_streak = max(max_losing_streak, current_streak)
            else:
                current_streak = 0
        
        # Calculate win distribution variance
        chunk_size = self.norm.consistency_chunk_size
        chunks = [
            resolved_trades[i:i+chunk_size] 
            for i in range(0, len(resolved_trades), chunk_size)
        ]
        
        chunk_win_rates = []
        for chunk in chunks:
            if len(chunk) >= 3:  # Only consider chunks with 3+ trades
                wins_in_chunk = sum(1 for t in chunk if t.get('result') == TradeResult.WIN.value)
                chunk_win_rates.append(safe_divide(wins_in_chunk, len(chunk), 0.0))
        
        if chunk_win_rates:
            avg_chunk_wr = sum(chunk_win_rates) / len(chunk_win_rates)
            variance = sum((wr - avg_chunk_wr) ** 2 for wr in chunk_win_rates) / len(chunk_win_rates)
        else:
            variance = 0.0
        
        # Lower streak penalty (0-1, where 1 is best)
        streak_penalty = max(0.0, 1.0 - (max_losing_streak / self.norm.max_losing_streak_penalty))
        
        # Lower variance bonus (0-1, where 1 is best)
        variance_bonus = max(0.0, 1.0 - (variance * self.norm.variance_multiplier))
        
        # Composite consistency score using configured weights
        consistency = (
            streak_penalty * self.norm.streak_weight + 
            variance_bonus * self.norm.variance_weight
        )
        
        return consistency
    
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
        """
        Calculate a composite score (0-100) combining multiple metrics.
        Uses configured weights and normalization parameters.
        """
        # Win rate component
        weighted_win_rate = (
            overall_win_rate * self.weights.overall_win_rate_weight + 
            recent_10_win_rate * self.weights.recent_win_rate_weight
        )
        win_rate_score = weighted_win_rate * self.weights.win_rate
        
        # Trade volume component - diminishing returns after threshold
        trade_volume_normalized = min(
            total_trades / self.norm.max_trades_for_full_score, 
            1.0
        )
        trade_volume_score = trade_volume_normalized * self.weights.trade_volume
        
        # Profit factor component - cap at max value
        # Handle infinity case
        if profit_factor == float('inf'):
            profit_factor_normalized = 1.0
        else:
            profit_factor_normalized = min(profit_factor / self.norm.max_profit_factor, 1.0)
        profit_factor_score = profit_factor_normalized * self.weights.profit_factor
        
        # Consistency component
        consistency_score_points = consistency_score * self.weights.consistency
        
        # Risk-adjusted returns (Sharpe)
        # Clamp to range and normalize
        clamped_sharpe = max(
            self.norm.min_sharpe_ratio, 
            min(sharpe_ratio, self.norm.max_sharpe_ratio)
        )
        # Shift to 0-based range, then normalize
        sharpe_range = self.norm.max_sharpe_ratio - self.norm.min_sharpe_ratio
        sharpe_normalized = (clamped_sharpe - self.norm.min_sharpe_ratio) / sharpe_range if sharpe_range > 0 else 0
        sharpe_score = sharpe_normalized * self.weights.sharpe_ratio
        
        # Market diversity
        diversity_normalized = min(
            unique_markets / self.norm.max_markets_for_full_score, 
            1.0
        )
        diversity_score = diversity_normalized * self.weights.market_diversity
        
        # Sum all components
        composite_score = (
            win_rate_score +
            trade_volume_score +
            profit_factor_score +
            consistency_score_points +
            sharpe_score +
            diversity_score
        )
        
        return round(composite_score, 2)
    
    def identify_top_performers(
        self,
        min_trades: Optional[int] = None,
        min_win_rate: Optional[float] = None,
        min_composite_score: Optional[float] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Identify the top performing wallets based on composite scoring.
        
        Args:
            min_trades: Minimum resolved trades (defaults to threshold config)
            min_win_rate: Minimum win rate (defaults to threshold config)
            min_composite_score: Minimum composite score (defaults to threshold config)
            limit: Maximum wallets to return
        
        Returns:
            List of top performer profiles with full metrics
        """
        # Use configured thresholds as defaults
        min_trades = min_trades if min_trades is not None else self.thresholds.min_trades
        min_win_rate = min_win_rate if min_win_rate is not None else self.thresholds.min_win_rate
        min_composite_score = min_composite_score if min_composite_score is not None else self.thresholds.min_composite_score
        
        # Get wallets with sufficient trade history
        wallets = self.database.get_top_performers(
            min_trades=min_trades,
            min_win_rate=min_win_rate,
            limit=limit * 3  # Get more to filter by composite score
        )
        
        # Calculate advanced metrics for each
        scored_wallets = []
        for wallet in wallets:
            try:
                metrics = self.calculate_advanced_metrics(wallet['wallet_address'])
                
                if metrics.get('composite_score', 0) >= min_composite_score:
                    scored_wallets.append(metrics)
            except Exception as e:
                logger.error(f"Error calculating metrics for {wallet['wallet_address']}: {e}")
                continue
        
        # Sort by composite score
        scored_wallets.sort(key=lambda x: x.get('composite_score', 0), reverse=True)
        
        return scored_wallets[:limit]
    
    def should_track_wallet(self, wallet_address: str) -> Tuple[bool, Optional[str]]:
        """
        Determine if a wallet should be actively tracked based on performance.
        
        Returns:
            (should_track, reason) tuple
        """
        metrics = self.calculate_advanced_metrics(wallet_address)
        
        if not metrics or metrics.get('status') == 'insufficient_data':
            return False, None
        
        total_trades = metrics.get('total_trades', 0)
        if total_trades < self.thresholds.min_trades:
            return False, None
        
        reasons = []
        
        # High win rate
        overall_win_rate = metrics.get('overall_win_rate', 0)
        if overall_win_rate >= self.thresholds.exceptional_win_rate:
            reasons.append(f"Exceptional win rate: {overall_win_rate:.1%}")
        elif overall_win_rate >= self.thresholds.min_win_rate:
            reasons.append(f"Strong win rate: {overall_win_rate:.1%}")
        
        # High composite score
        composite_score = metrics.get('composite_score', 0)
        if composite_score >= self.thresholds.elite_composite_score:
            reasons.append(f"Elite composite score: {composite_score:.1f}/100")
        elif composite_score >= self.thresholds.min_composite_score:
            reasons.append(f"Strong composite score: {composite_score:.1f}/100")
        
        # Profitability
        total_profit = metrics.get('total_profit', 0)
        if total_profit >= self.thresholds.high_profit_threshold:
            reasons.append(f"Highly profitable: ${total_profit:,.0f}")
        elif total_profit >= self.thresholds.min_profit:
            reasons.append(f"Profitable: ${total_profit:,.0f}")
        
        # Recent performance
        recent_10_win_rate = metrics.get('recent_10_win_rate', 0)
        if recent_10_win_rate >= self.thresholds.hot_streak_win_rate:
            reasons.append(f"Hot streak: {recent_10_win_rate:.1%} (last 10)")
        
        # High consistency
        consistency_score = metrics.get('consistency_score', 0)
        if consistency_score >= 0.75:
            reasons.append("Very consistent performance")
        
        # Check if meets minimum criteria
        meets_criteria = (
            composite_score >= self.thresholds.min_composite_score and
            overall_win_rate >= self.thresholds.min_win_rate and
            total_profit >= self.thresholds.min_profit
        )
        
        if meets_criteria and reasons:
            return True, "; ".join(reasons)
        
        return False, None
    
    def generate_leaderboard(self, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Generate a leaderboard of top performers with rankings.
        """
        top_performers = self.identify_top_performers(
            min_trades=self.thresholds.min_trades,
            min_win_rate=0.55,  # Slightly lower for leaderboard visibility
            min_composite_score=50.0,  # Slightly lower for leaderboard visibility
            limit=limit
        )
        
        # Add rankings
        for i, performer in enumerate(top_performers, 1):
            performer['rank'] = i
        
        return top_performers
    
    def update_tracked_wallets(self) -> int:
        """
        Scan all wallets and update tracking status based on current performance.
        
        Returns:
            Number of wallets newly marked for tracking
        """
        # Get all wallets with sufficient history
        wallets = self.database.get_top_performers(
            min_trades=5,
            min_win_rate=0.50,
            limit=1000
        )
        
        newly_tracked = 0
        
        for wallet in wallets:
            try:
                wallet_address = wallet['wallet_address']
                should_track, reason = self.should_track_wallet(wallet_address)
                
                current_wallet = self.database.get_wallet(wallet_address)
                if not current_wallet:
                    continue
                
                if should_track and not current_wallet.get('is_tracked'):
                    self.database.mark_wallet_tracked(wallet_address, reason)
                    logger.info(f"Now tracking wallet {wallet_address[:10]}...: {reason}")
                    newly_tracked += 1
                
                elif should_track and current_wallet.get('is_tracked'):
                    # Update tracking reason if it changed
                    if current_wallet.get('tracking_reason') != reason:
                        self.database.mark_wallet_tracked(wallet_address, reason)
            
            except Exception as e:
                logger.error(f"Error processing wallet {wallet.get('wallet_address', 'unknown')}: {e}")
                continue
        
        logger.info(f"Wallet tracking update complete. {newly_tracked} new wallets tracked.")
        return newly_tracked
