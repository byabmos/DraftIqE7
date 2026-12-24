"""The measurement of the advice: runs on invented figures, and judges by the other half."""

import importlib.util
from dataclasses import replace
from pathlib import Path

import coach_world as world
from draftiqe7.models.rta_stats import HeroRecord, Meeting
from stats_samples import counted, sid

TOOL = Path(__file__).parents[1] / "tools" / "check_advice.py"
spec = importlib.util.spec_from_file_location("check_advice", TOOL)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def snapshot(matchups, teammates):
    """Even heroes do well by the first table, odd ones by the second, if it is True."""
    def table(good):
        return {sid(a): {sid(b): Meeting(2_000, 0.6 if a % 2 == good else 0.4,
                                         0.1 if a % 2 == good else -0.1)
                         for b in range(1, 41) if b != a} for a in range(1, 41)}
    records = {sid(n): record(n) for n in range(1, 41)}
    return replace(counted(battles=40_000), heroes=records, enemies=table(matchups),
                   partners=table(teammates), sets={}, artifacts={}, names={})


def record(n):
    return HeroRecord(4_000 + n, 3_000 + n, 1_500, 1_000, 200, 0)


def test_it_shows_a_gain_only_where_the_other_half_agrees():
    for teammates, sign in ((0, 1), (1, -1)):
        tally = tool.simulate(world.CATALOG, snapshot(0, teammates),
                              (tool.MATCHUPS,), (tool.TEAMMATES,), 24)
        duel = tally.against[tool.RANDOM]
        assert sum(duel.picks) > 20 and sign * sum(a - b for a, b in duel.effects) > 0
        assert "points beyond chance" in tally.text()


def test_without_data_it_says_what_is_missing(tmp_path, capsys):
    assert tool.main([str(tmp_path)]) == 1
    assert "needs hero data" in capsys.readouterr().out
