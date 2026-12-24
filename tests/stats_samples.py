"""Invented statistics of invented heroes, for all tests of the statistics."""

from datetime import date, timedelta

from draftiqe7.models.rta_stats import HeroRates, HeroRecord, Meeting, Named, StatsSnapshot, Worn

TODAY = date(2026, 5, 20)


def sid(number):
    return f"sample:{number}"


def counted(until=TODAY, battles=1000, heroes=8, factor=1.0, **changes):
    """Hero 1 is picked most; the last hero only 40 times, too few for a win rate."""
    records = {}
    for n in range(1, heroes + 1):
        picked = 40 if n == heroes else int((800 - 70 * n) * factor)
        banned = picked // 10
        played = picked - banned
        records[sid(n)] = HeroRecord(picked, played, int(played * (0.45 + n / 100)), banned,
                                     n * 20, 60 if n < 4 else 0)
    return StatsSnapshot(**{
        "source": "e7meta", "group": "top", "season": "Sample Season", "season_code": "s2",
        "players": "20 sample players", "since": date(2026, 5, 1), "until": until,
        "battles": battles, "heroes": records,
        "partners": {sid(1): {sid(2): Meeting(200, 0.6, 0.12), sid(3): Meeting(40, 0.5, 0.01)}},
        "enemies": {sid(1): {sid(2): Meeting(150, 0.4, -0.1)},
                    sid(2): {sid(1): Meeting(150, 0.6, 0.1)}},
        "sets": {sid(1): Worn(500, ((("set_a", "set_b"), 300), (("set_a",), 100)))},
        "artifacts": {sid(1): Worn(480, ((("ring",), 240),))},
        "names": {"set_a": "Sample Set", "set_b": "Other Set", "ring": "Sample Ring"},
        **changes})


def rates(group="gold", until=TODAY, **changes):
    """Without numbers of matches. Hero 9 always wins, but is hardly ever picked."""
    return StatsSnapshot(**{
        "source": "smilegate", "group": group, "season": "Sample Season", "season_code": "s2",
        "players": f"Players in {group.title()} league", "since": date(2026, 5, 1),
        "until": until, "battles": None,
        "heroes": {sid(1): HeroRates(0.3, 0.52, 0.1), sid(2): HeroRates(0.2, 0.48, 0.4),
                   sid(9): HeroRates(0.0002, 1.0, 0.0)},
        "named": {sid(1): Named((sid(2),), (sid(9),))}, **changes})


def days_before(number):
    return TODAY - timedelta(days=number)
