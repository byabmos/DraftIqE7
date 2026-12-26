"""An invented game for the tests of the coach: 40 heroes, entries and counted matches."""

from dataclasses import replace

from draftiqe7.coach.model import Situation
from draftiqe7.draft.rules import current_rules
from draftiqe7.draft.state import Action, Draft, Kind, Side
from draftiqe7.models.hero import parse_catalog
from draftiqe7.models.rta_stats import HeroRecord, Meeting
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.stats.book import StatsBook
from draftiqe7.stats.store import StatsStore
from hero_datasets import dataset, effect, hero
from stats_samples import TODAY, counted, sid
from test_knowledge import book, text_of

MINE, THEIRS = Side.MINE, Side.THEIRS
COUNT = 40
EFFECTS = [effect(id="sample:barrier", name="Sample Barrier"),
           effect(id="sample:stun", name="Sample Stun", kind="debuff")]


def _skills(n):
    """Every fifth hero helps allies, the next one stuns. The others only attack."""
    text, effects = {0: ("Sample light grants all allies a barrier.", ["sample:barrier"]),
                     1: ("Sample bell attacks all enemies and stuns them.", ["sample:stun"])
                     }.get(n % 5, ("Sample blade attacks the enemy.", []))
    return [{"slot": 1, "name": "Sample Strike", "description": text_of(n)},
            {"slot": 3, "name": "Sample Skill", "description": text, "effects": effects}]


CATALOG = parse_catalog(dataset(*(hero(
    n, name=f"Sample Hero {n:02}", element=("Sample Red", "Sample Blue")[n % 2],
    hero_class=("Sample Guard", "Sample Caster")[n % 2], skills=_skills(n),
    stats={"Sample Attack": 1000 + 37 * n % 90, "Sample Health": 5000 + 53 * n % 90,
           "Sample Defense": 500 + 71 * n % 90, "Sample Speed": 100 + 7 * n % 30})
    for n in range(1, COUNT + 1)), effects=EFFECTS), approved=frozenset())

READY, BUILT = Readiness.READY, Readiness.BUILT


def roster(*ready, **entries):
    """Hero numbers that are ready. h7=BUILT and the like for others."""
    found = {sid(n): RosterEntry(sid(n), READY) for n in ready}
    for key, value in entries.items():
        number = sid(key[1:])
        found[number] = (value if isinstance(value, RosterEntry)
                         else RosterEntry(number, value))
    return found


EVERYBODY = roster(*range(1, COUNT + 1))


def library(*entries):
    return book(*entries, heroes=CATALOG)


def matches(tmp_path, partners=None, enemies=None, today=TODAY, late=(), banned=(),
            winners=(), prebanned=None, **changes):
    """Counted matches of the top players. A pair is (games, win rate, gap).

    Everybody is opened with in about every tenth pick, but the late ones never. Everybody
    is banned at the end after about every tenth pick, but the `banned` ones after four of
    ten. Everybody wins half, but the `winners` six of ten. `prebanned`: in how many of the 40,000
    matches somebody is, if not in a few by the number.
    """
    def table(pairs):
        found = {}
        for (a, b), numbers in (pairs or {}).items():
            found.setdefault(sid(a), {})[sid(b)] = Meeting(*numbers)
        return found
    records = {sid(n): HeroRecord(
        10_000 - 100 * n, 9_000 - 100 * n, 4_500 - 50 * n, 1_000, 200 * n, 1_000)
               for n in range(1, COUNT + 1)}
    records |= {sid(n): records[sid(n)]._replace(first=0) for n in late}
    records |= {sid(n): HeroRecord(10_000, 6_000, 3_000, 4_000, 200 * n, 1_000) for n in banned}
    records |= {sid(n): records[sid(n)]._replace(
        won=records[sid(n)].played * 6 // 10) for n in winners}
    records |= {sid(n): records[sid(n)]._replace(prebanned=count)
                for n, count in (prebanned or {}).items()}
    store = StatsStore(tmp_path)
    store.save([replace(
        counted(battles=40_000), heroes=records, partners=table(partners),
        enemies=table(enemies), sets={}, artifacts={}, names={}, **changes)])
    return StatsBook(store, lambda: today)


def drafted(first=MINE, league=None, *, bans=(37, 38, 39, 40), picks=(), final=()):
    """A draft with these hero numbers, entered in the order of the rules."""
    draft = Draft(current_rules(), first, league)
    for place, n in enumerate(bans):
        draft = draft.add(Action(Kind.PRE_BAN, MINE if place < 2 else THEIRS, sid(n)))
    for n in picks:
        draft = draft.add(Action(Kind.PICK, draft.turn().side, sid(n)))
    for side, n in final:
        draft = draft.add(Action(Kind.FINAL_BAN, side, sid(n)))
    return draft


def ask(coach, draft, heroes=None, **changes):
    return coach.advise(Situation(draft, EVERYBODY if heroes is None else heroes, **changes))


def suggested(advice):
    return [suggestion.hero for suggestion in advice.suggestions]



def evident(advice):
    """Those with evidence for this very draft, without the general choices after them."""
    return [suggestion.hero for suggestion in advice.suggestions if not suggestion.general]
