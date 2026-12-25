"""The opponent's team: what it threatens, and what may come next."""

from draftiqe7.coach.evidence import STEPS, Library, Observations, capped, listed, reviewed, weight
from draftiqe7.coach.model import Answer, Basis, Likely, Reason, Threat
from draftiqe7.coach.shape import WANTED, Roles
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Kind as DraftKind
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.book import Item
from draftiqe7.knowledge.entries import Kind

MINE, THEIRS = Side.MINE, Side.THEIRS


class Enemies:
    def __init__(self, table: Table, library: Library, seen: Observations, roles: Roles) -> None:
        self.table, self.library, self.seen, self.roles = table, library, seen, roles
        self.name = seen.name
        self.mine, self.theirs = table.draft.lineup(MINE), table.draft.lineup(THEIRS)

    def threats(self) -> tuple[Threat, ...]:
        """Every enemy hero still in the draft, the one with most against you first."""
        found = [self.threat(hero) for hero in self.theirs]
        return tuple(sorted(found, key=lambda threat: -threat.points))

    def threat(self, hero: str) -> Threat:
        if hero not in self.table.known:
            return Threat(hero, False, (), (), 0, (
                "Known by name only. Nothing can be said about it until the hero data has it.",),
                0)
        name, against = self.name, []
        for item in self.library.does.get(hero, ()):
            entry = item.entry
            others = [other for other in entry.heroes if other != hero]
            hit = [mine for mine in entry.against if mine in self.mine]
            if hit and set(others) <= set(self.theirs):
                together = f" together with {listed(map(name, others))}" if others else ""
                against.append(reviewed(item, f"Counters your {listed(map(name, hit))}{together}.",
                                        weight(item) * len(hit), hit))
            elif entry.kind is not Kind.COUNTER and set(others) <= set(self.theirs):
                against.append(reviewed(
                    item, f"Works with {listed(map(name, others))} of its team.", 1, others))
        clear = [self.seen.reason(pair, f"Against your {name(mine)} it")
                 for mine in self.mine if (pair := self.seen.matchup(hero, mine))
                 and self.seen.effect(pair) > 0]
        against += capped(clear)
        answers, away = self._answers(hero)
        watch = tuple(f"{finding.role.value.capitalize()}: {finding.why}"
                      for finding in self.roles.of(hero)) or (
            "Its role is unknown. Look at its skills.",)
        if self.table.builds and (usual := self.table.builds.usual(hero)).text:
            likely = self.table.builds.likely(
                hero, [other for other in self.theirs if other != hero],
                self.table.picks[THEIRS].index(hero) + 1).text
            speed = f" Speed {usual.speeds.text}." if usual.speeds else ""
            watch += (f"Usual builds: {likely}{speed} {usual.origin}".replace(":  ", ": "),)
        return Threat(hero, True, tuple(against), answers, away, watch,
                      sum(reason.points for reason in against))

    def _answers(self, hero: str) -> tuple[tuple[Answer, ...], int]:
        found, away = [], 0
        for item in self.library.against.get(hero, ()):
            heroes = item.entry.heroes
            absent = [one for one in heroes if one not in self.mine]
            if not absent or self.table.can_complete(MINE, absent, self.table.places[MINE]):
                found.append(Answer(heroes, not absent, reviewed(
                    item, item.entry.claim, weight(item), heroes)))
            else:
                away += 1
        return tuple(sorted(found, key=lambda answer: not answer.picked)), away

    def rests_on(self) -> tuple[str, int, int] | None:
        """The one hero most of the team's answers and combinations need, if there is one
        whom the opponent can still ban: the hero, how many need it, and how many there are."""
        draft, mine = self.table.draft, set(self.mine)
        if draft.chosen(DraftKind.FINAL_BAN, THEIRS):
            return None
        needed: list[set[str]] = []  # for each thing the team can do, who could do it
        for enemy in self.theirs:
            able = {one for item in self.library.against.get(enemy, ())
                    if weight(item) > 1 and mine.issuperset(item.entry.heroes)
                    for one in item.entry.heroes}
            able |= {one for one in self.mine if (pair := self.seen.matchup(one, enemy))
                     and self.seen.effect(pair) >= STEPS[1][0]}
            if able:
                needed.append(able)
        combinations = {item.id: item for one in self.mine
                        for item in self.library.does.get(one, ())
                        if item.entry.kind is not Kind.COUNTER
                        and mine.issuperset(item.entry.heroes)}
        safe = draft.protected(MINE)
        found = []
        for hero in self.mine:
            alone = sum(able == {hero} for able in needed) + sum(
                hero in item.entry.heroes for item in combinations.values())
            if hero not in safe and alone >= 2:
                found.append((alone, hero))
        every = len(needed) + len(combinations)
        if not found or 3 * max(found)[0] < 2 * every:
            return None
        most, hero = max(found)
        return hero, most, every

    def replies(self, most: int = 5) -> tuple[Likely, ...]:
        """Heroes with a reason to be the opponent's next pick, and still free for them.

        How often a hero is picked only decides between those; it is no reason.
        """
        reasons: dict[str, list[Reason]] = {}
        for mine in self.mine:
            for item in self.library.against.get(mine, ()):
                self._add(reasons, item, f"counters your {self.name(mine)}")
        for ally in self.theirs:
            for item in self.library.does.get(ally, ()):
                if item.entry.kind is not Kind.COUNTER:
                    self._add(reasons, item, "works with its team")
        for hero, found in self._clear().items():
            if self.table.free(THEIRS, hero):
                reasons.setdefault(hero, []).extend(capped(found))
        if looks := self.table.their_style:  # decides a little between those with a reason
            for hero, found in reasons.items():
                if any(self.roles.set(hero) & set(WANTED.get(s, ())) for s in looks.styles):
                    found.append(Reason(Basis.MET, f"It would fit: their team {looks.said}. That "
                                        "is a guess.", 1))
        ranked = sorted(reasons, key=lambda hero: (
            -sum(r.points for r in reasons[hero]), -self.seen.popularity(hero), hero))
        return tuple(Likely(hero, tuple(sorted(reasons[hero], key=lambda r: -r.points)),
                            hero in self.table.pool) for hero in ranked[:most])

    def _add(self, reasons: dict[str, list[Reason]], item: Item, does: str) -> None:
        absent = [hero for hero in item.entry.heroes if hero not in self.theirs]
        if not absent or not self.table.can_complete(THEIRS, absent, self.table.places[THEIRS]):
            return
        for hero in absent:
            others = [self.name(other) for other in item.entry.heroes if other != hero]
            together = f" together with {listed(others)}" if others else ""
            known = reasons.setdefault(hero, [])
            if all(item.entry.why != other.why for other in known):  # the same entry again
                known.append(reviewed(item, f"It {does}{together}.",
                                      weight(item) if len(absent) == 1 else 1, (hero,)))

    def _clear(self) -> dict[str, list[Reason]]:
        """Heroes who did clearly better against this team, or with their own."""
        found: dict[str, list[Reason]] = {}
        for mine in self.mine:
            for pair in self.seen.matchups(mine):
                turned = self.seen.matchup(pair.other, mine) if pair.gap < 0 else None
                if turned and self.seen.effect(turned) > 0:
                    found.setdefault(pair.other, []).append(self.seen.reason(
                        turned, f"Against your {self.name(mine)} it"))
        for ally in self.theirs:
            for pair in self.seen.partners(ally):
                turned = self.seen.pair(pair.other, ally)
                if turned and self.seen.effect(turned) > 0:
                    found.setdefault(pair.other, []).append(self.seen.reason(
                        turned, f"With {self.name(ally)} the team"))
        return found
