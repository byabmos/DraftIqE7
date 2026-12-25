"""Why each hero in the draft was taken or banned, in a few words.

For the player's own steps it is what the coach made of the hero at that moment. What the
opponent thought nobody knows: there it is what speaks for the step, called "probably". Where
nothing does, nothing is said.
"""

from draftiqe7.coach.bans import NOTHING_CLEAR, BanJudge
from draftiqe7.coach.evidence import OFTEN, Library, Observations, fitted, listed, steps, weight
from draftiqe7.coach.model import StyleGuess, Suggestion
from draftiqe7.coach.shape import STYLE_NAMES, Roles, missing, said_plainly
from draftiqe7.coach.style import StyleReader
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.entries import Confidence, Kind
from draftiqe7.models.rta_stats import TOP

MINE, THEIRS = Side.MINE, Side.THEIRS
PROBABLY = "Probably: "
READY_ONLY = "Ready and still free"  # the headline of a pick for which nothing speaks
LEAST_STYLE = 0.05  # how much more of a style than of all others a ban has to hit
OFTEN_BANNED = 0.25  # of its picks, before a final ban is called usual
OFTEN_FIRST = 0.03  # share of all matches it opens
BY_HABIT = 1  # what a habit counts beside results, which count 2 to 6


def _where(seen: Observations) -> str:
    return "by top players" if seen.group == TOP else f"in {seen.players}"


def said(judged: Suggestion) -> str:
    """The headline, unless it names nothing that speaks for the hero."""
    return "" if judged.headline.startswith((NOTHING_CLEAR, READY_ONLY)) else judged.headline


def own_pre_ban(bans: BanJudge, hero: str) -> str:
    return said(bans.pre_ban(hero)) or _often_pre_banned(bans.seen, hero)


def own_final_ban(bans: BanJudge, hero: str) -> str:
    return said(bans.final_ban(hero, MINE))


def their_pre_ban(seen: Observations, styles: StyleReader, looks: StyleGuess | None, hero: str
                  ) -> str:
    """What their team seems to fear, once that can be told, or else what many players do."""
    if looks and looks.confidence is not Confidence.LOW:
        found = styles.breaks(hero)
        for style in looks.styles:
            if style in found and found[style][0] >= LEAST_STYLE:
                return f"{PROBABLY}breaks a {STYLE_NAMES[style]} team"
    often = _often_pre_banned(seen, hero) or _strong_in_general(seen, hero)
    return PROBABLY + often[0].lower() + often[1:] if often else ""


def their_final_ban(bans: BanJudge, hero: str) -> str:
    if why := said(bans.final_ban(hero, THEIRS)):
        return PROBABLY + why[0].lower() + why[1:]
    stats = bans.seen.hero(hero)
    return (f"{PROBABLY}often banned at the end {_where(bans.seen)}"
            if stats and stats.ban and stats.ban.value >= OFTEN_BANNED else "")


def _strong_in_general(seen: Observations, hero: str) -> str:
    record = seen.record(hero)
    return record.plain if record and record.points > 0 else ""


def _often_pre_banned(seen: Observations, hero: str) -> str:
    stats = seen.hero(hero)
    return (f"Often pre-banned {_where(seen)}"
            if stats and stats.preban and stats.preban.value >= OFTEN else "")


def their_pick(table: Table, library: Library, seen: Observations, roles: Roles, hero: str) -> str:
    """The clearest of what it does to my picks, for theirs, and what others do. `table`: the
    draft before the pick."""
    mine, theirs, name = table.picks[MINE], table.picks[THEIRS], seen.name
    against: dict[str, int] = {}
    together: dict[str, int] = {}
    for item in library.does.get(hero, ()):
        entry = item.entry
        if entry.kind is Kind.COUNTER and {hero, *theirs}.issuperset(entry.heroes):
            for enemy in set(entry.against) & set(mine):
                against[enemy] = max(against.get(enemy, 0), weight(item))
        elif entry.kind is not Kind.COUNTER:
            for ally in set(entry.heroes) & set(theirs):
                together[ally] = max(together.get(ally, 0), weight(item))
    for others, found, look in ((mine, against, seen.matchup), (theirs, together, seen.pair)):
        for other in others:
            if (pair := look(hero, other)) and (points := steps(seen.effect(pair))) > 0:
                found[other] = max(found.get(other, 0), points)
    reasons = []
    if against:
        hit = [name(one) for one in sorted(against, key=lambda one: (-against[one], one))]
        reasons.append((sum(against.values()), fitted(*(
            f"{PROBABLY}strong against your {listed(hit[:most])}" for most in (2, 1)))))
    if together:
        best = max(sorted(together), key=lambda one: together[one])
        reasons.append((together[best], f"{PROBABLY}works well with their {name(best)}"))
    if len(theirs) >= 2 and (needs := [need for need in missing(theirs, roles)
                                       if roles.set(hero) & set(need.roles)]):
        reasons.append((BY_HABIT, f"{PROBABLY}they still needed "
                        f"{_theirs(said_plainly(needs[0], roles.of(hero)))}"))
    stats = seen.hero(hero)
    if stats and not mine and not theirs and stats.first and stats.first.value >= OFTEN_FIRST:
        reasons.append((BY_HABIT, f"{PROBABLY}often picked first {_where(seen)}"))
    elif stats and stats.pick.value >= OFTEN:
        reasons.append((BY_HABIT, f"{PROBABLY}often picked {_where(seen)}"))
    elif general := _strong_in_general(seen, hero):
        reasons.append((BY_HABIT, PROBABLY + general[0].lower() + general[1:]))
    return max(reasons, key=lambda entry: entry[0])[1] if reasons else ""


def _theirs(need: str) -> str:
    return need.replace("your allies", "the others")
