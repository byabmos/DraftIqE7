"""Current RTA statistics: kept on this PC, looked up quickly, never without their scope.

The rest of the app uses StatsBook and nothing below it. See docs/statistics.md.
"""

from draftiqe7.models.rta_stats import LEAGUES, TOP
from draftiqe7.stats.book import (
    Age,
    Change,
    Common,
    Figure,
    Freshness,
    HeroStats,
    Measure,
    Origin,
    PairStats,
    Scope,
    Share,
    StatsBook,
    Trend,
    TrendPoint,
)
from draftiqe7.stats.rank import RankChoice, load_rank, save_rank
from draftiqe7.stats.store import StatsStore
from draftiqe7.stats.update import Outcome, StatsUpdate, group_name

__all__ = [
    "LEAGUES", "TOP", "Age", "Change", "Common", "Figure", "Freshness", "HeroStats", "Measure",
    "Origin", "Outcome", "PairStats", "RankChoice", "Scope", "Share", "StatsBook", "StatsStore",
    "StatsUpdate", "Trend", "TrendPoint", "group_name", "load_rank", "save_rank",
]
