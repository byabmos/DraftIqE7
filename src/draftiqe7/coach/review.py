"""Looking back at a whole draft: what fitted, what stayed open, and what nobody knows.

It says what the evidence shows about the two teams. It never says who should win.
"""

from draftiqe7.coach.bans import BanJudge
from draftiqe7.coach.enemies import Enemies
from draftiqe7.coach.evidence import listed
from draftiqe7.coach.model import EVIDENCE, Line
from draftiqe7.coach.shape import missing
from draftiqe7.draft.state import Kind, Side
from draftiqe7.knowledge.entries import Kind as Entry

MINE, THEIRS = Side.MINE, Side.THEIRS


def review(enemies: Enemies, bans: BanJudge) -> tuple[Line, ...]:
    mine = enemies.mine
    lines = [*_combinations(enemies, MINE, "Your combination"),
             *_combinations(enemies, THEIRS, "Their combination"), *_answered(enemies)]
    lacking = missing(mine, enemies.roles)
    if lacking:
        lines.append(Line("Your team lacks", "Nobody left is known to bring "
                          f"{listed(need.name for need in lacking)}.", False))
    elif mine:
        lines.append(Line("Your team's shape", "Damage, a front line and help for allies are all "
                          "there, by the roles that are known.", True))
    return (*lines, *_final_ban(enemies, bans), _speeds(enemies))


def _answered(enemies: Enemies) -> list[Line]:
    """For each enemy hero left: who answers it, what it does, or that nobody knows."""
    lines, silent, name = [], [], enemies.name
    for threat in enemies.threats():
        have = [answer for answer in threat.answers if answer.picked]
        worst = [reason.text for reason in threat.against_you
                 if reason.points > 0 and set(reason.heroes) & set(enemies.mine)]
        if have:
            lines.append(Line(f"{name(threat.hero)} is answered", have[0].reason.text, True))
        if worst:
            lines.append(Line(f"{name(threat.hero)} is a danger", worst[0], False))
        if not have and not worst:
            silent.append(name(threat.hero))
    if silent:
        lines.append(Line("Nothing on record", "No reviewed entry or clear result says how your "
                          f"team does against {listed(silent)}."))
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
    return [Line(f"Your final ban: {enemies.name(chosen[0])}", for_it[0] if for_it else
                 "Nothing on record speaks for this choice.", True if for_it else None)]


def _speeds(enemies: Enemies) -> Line:
    roster, name = enemies.table.situation.roster, enemies.name
    known = {hero: roster[hero].speed for hero in enemies.mine
             if hero in roster and roster[hero].speed}
    if not known:
        text = "You have entered no Speed for these heroes"
    else:
        text = "By the Speed you entered: " + ", then ".join(
            f"{name(hero)} ({known[hero]})" for hero in sorted(known, key=lambda h: -known[h]))
        rest = [name(hero) for hero in enemies.mine if hero not in known]
        text += f". Not entered: {listed(rest)}" if rest else ""
    return Line("Turn order", f"{text}. The opponent's real speeds are unknown, so nobody can "
                "say who moves first.")
