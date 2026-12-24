"""Current RTA statistics: kept on this PC, looked up quickly, never without their scope.

The rest of the app uses StatsBook. New figures come from ingest/rta.py, which alone
uses the internet. See docs/statistics.md.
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
    group_name,
)
from draftiqe7.stats.rank import RankChoice, load_rank, save_rank
from draftiqe7.stats.store import StatsStore

__all__ = [
    "LEAGUES", "TOP", "Age", "Change", "Common", "Figure", "Freshness", "HeroStats", "Measure",
    "Origin", "PairStats", "RankChoice", "Scope", "Share", "StatsBook", "StatsStore",
    "Trend", "TrendPoint", "group_name", "load_rank", "save_rank",
]
