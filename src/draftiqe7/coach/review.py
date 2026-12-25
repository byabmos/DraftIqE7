"""Looking back at a whole draft: what fitted, and what stayed open.

It says what the evidence shows about the two teams. It never says who should win, and
nothing of what nobody can know, such as the opponent's gear.
"""

from draftiqe7.coach.bans import BanJudge
from draftiqe7.coach.battle import either, turn_order
from draftiqe7.coach.enemies import Enemies
from draftiqe7.coach.evidence import STEPS, listed
from draftiqe7.coach.model import EVIDENCE, Line
from draftiqe7.coach.shape import missing
from draftiqe7.draft.state import Kind, Side
from draftiqe7.knowledge.entries import Kind as Entry

MINE, THEIRS = Side.MINE, Side.THEIRS
CLEARLY = STEPS[1][0]  # an effect from which one hero counts as an answer to another


def review(enemies: Enemies, bans: BanJudge, passed_over: str | None) -> tuple[Line, ...]:
    """`passed_over`: who was suggested first for the player's last pick, if the player took
    somebody else."""
    return (*_combinations(enemies, MINE, "Your combination"),
            *_combinations(enemies, THEIRS, "Their combination"), *_answered(enemies),
            *_shape(enemies, passed_over), *_final_ban(enemies, bans), *_speeds(enemies))


def _shape(enemies: Enemies, passed_over: str | None) -> list[Line]:
    """What the team lacks, and whose doing that was. A gap that the ban tore or the advice
    left is no fault of the player."""
    picks, roles, name = enemies.table.picks[MINE], enemies.roles, enemies.name
    if not picks:
        return []
    never, now = missing(picks, roles), missing(enemies.mine, roles)
    if not now:
        return [Line("Your team's shape", "Damage, a front line and help for allies are all "
                     "there, by the roles that are known.", True)]
    lines = []
    if torn := [need.name for need in now if need not in never]:
        lines.append(Line("What the ban took", f"Without {listed(map(name, _gone(enemies)))} "
                          f"nobody left is known to bring {listed(torn)}."))
    for need in never:
        by_choice = passed_over and roles.set(passed_over) & set(need.roles)
        lines.append(Line(f"Nobody brings {need.name}", f"{name(passed_over)}, the first "
                          "suggestion for your last pick, would have." if by_choice else
                          "None of your ready heroes could add it at a small cost at the end.",
                          False if by_choice else None))
    return lines


def _gone(enemies: Enemies) -> tuple[str, ...]:
    return enemies.table.draft.chosen(Kind.FINAL_BAN, THEIRS)


def _answered(enemies: Enemies) -> list[Line]:
    """For each enemy hero left who answers it and what it does. Where nothing is known,
    nothing is said."""
    lines, name, seen = [], enemies.name, enemies.seen
    for threat in enemies.threats():
        have = [answer.reason.text for answer in threat.answers if answer.picked]
        pairs = [pair for mine in enemies.mine if (pair := seen.matchup(mine, threat.hero))
                 and seen.effect(pair) >= CLEARLY]
        if not have and pairs:
            best = max(pairs, key=seen.effect)
            have = [seen.reason(best, f"Against it your {name(best.hero)}").text]
        worst = [reason.text for reason in threat.against_you
                 if reason.points > 0 and set(reason.heroes) & set(enemies.mine)]
        if have:
            lines.append(Line(f"{name(threat.hero)} is answered", have[0], True))
        if worst:
            lines.append(Line(f"{name(threat.hero)} is a danger", worst[0], False))
    return lines


def _combinations(enemies: Enemies, side: Side, title: str) -> list[Line]:
    draft, name = enemies.table.draft, enemies.name
    team, picked, good = set(draft.lineup(side)), set(draft.picks(side)), side is MINE
    items = {item.id: item for hero in draft.picks(side)
             for item in enemies.library.does.get(hero, ())
             if item.entry.kind is not Entry.COUNTER and picked.issuperset(item.entry.heroes)}
    lines = []
    for item in items.values():
        whole = team.issuperset(item.entry.heroes)
        lines.append(Line(f"{title}: {listed(map(name, item.entry.heroes))}",
                          item.entry.claim if whole else "The final ban broke it apart.",
                          whole is good))
    return lines


def _final_ban(enemies: Enemies, bans: BanJudge) -> list[Line]:
    chosen = enemies.table.draft.chosen(Kind.FINAL_BAN, MINE)
    if not chosen:
        return []
    for_it = [reason.text for reason in bans.final_ban(chosen[0], MINE).reasons
              if reason.points > 0 and reason.basis in EVIDENCE]
    return [Line(f"Your final ban: {enemies.name(chosen[0])}", text, True) for text in for_it[:1]]


def _speeds(enemies: Enemies) -> list[Line]:
    """The order of the player's own heroes, as far as their Speed is known and tells."""
    roster = enemies.table.situation.roster
    known = {hero: roster[hero].speed for hero in enemies.mine
             if hero in roster and roster[hero].speed}
    if len(known) < 2:
        return []
    order = turn_order(known)
    close = " Where it says or, chance at the start decides." if len(order) < len(known) else ""
    return [Line("Your turn order", "By your Speed: " + ", then ".join(
        either(f"{enemies.name(hero)} ({known[hero]})" for hero in group) for group in order)
        + f".{close}")]
