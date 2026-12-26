"""Everybody the player can pick now, best first, and who belongs in the protected place."""

from collections.abc import Mapping
from dataclasses import replace

from draftiqe7.coach.evidence import Library, Observations, listed
from draftiqe7.coach.model import EVIDENCE, Basis, Suggestion
from draftiqe7.coach.passives import revives
from draftiqe7.coach.picks import OFTEN_BANNED, PickJudge, third_in_turn
from draftiqe7.coach.plan import Planner
from draftiqe7.coach.roles import opening_move
from draftiqe7.coach.shape import NEEDS, Roles
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Action, Kind, Side
from draftiqe7.roster import is_eligible

PARTNERS = 60  # how many of the best are tried as the second of two picks, to stay quick
FEW = 3  # with so few ready heroes left who could replace it, a loss weighs more
USUAL_BAN = 0.2  # one of five is banned at the end; assumed for a hero without figures


class Ranking:
    def __init__(self, table: Table, library: Library, seen: Observations, roles: Roles,
                 names: Mapping[str, str], heroes: list[str] | None = None) -> None:
        """`heroes`: who is judged, if that is known; else everybody who may be suggested."""
        self._table, self._library, self._seen = table, library, seen
        self._roles, self._names = roles, names
        self._judge = PickJudge(table, library, seen, roles)
        alone = [self._judge.judge(hero) for hero in (
            table.candidates() if heroes is None else heroes)]
        self._planner = Planner(table, roles, {s.hero: s.total for s in alone})
        self._judged = {s.hero: self._planner.judged(s) for s in alone}
        self.found = sorted(self._judged.values(), key=self._place)

    def _place(self, s: Suggestion) -> tuple:
        """Evidence for this draft comes first, and whoever meets a need that would else stay
        open; then the general choices. Readiness only decides between equals, and only when
        that is equal too, how often a hero is picked."""
        first = s.supported or s.total > 0 and self._planner.fills_in_time(s.hero)
        built_only = not is_eligible(self._table.situation.roster[s.hero])
        return (not first, tuple(-part for part in s.order), built_only,
                -self._seen.popularity(s.hero), self._names.get(s.hero, ""), s.hero)

    def judged(self, hero: str) -> Suggestion:
        """Also a hero who cannot be picked, to say why not."""
        return self._judged.get(hero) or self._planner.judged(self._judge.judge(hero))

    def shown(self, judged: Suggestion) -> Suggestion:
        """With what only the few need that are shown."""
        in_time = self._planner.fills_in_time(judged.hero)
        return replace(self._judge.completed(judged), general=not judged.supported,
                       headline=self._judge.headline(judged, in_time))

    # The protected place

    @property
    def safe_now(self) -> bool:
        """Whether this turn has the place with Ban Protection."""
        return self._judge.safe_now

    def _after(self, hero: str, others: list[str]) -> "Ranking":
        """The others as the next pick of this turn, once this hero is entered."""
        draft = self._table.draft.add(Action(Kind.PICK, Side.MINE, hero))
        table = Table(replace(self._table.situation, draft=draft, target=None), self._table.known,
                      self._table.their_style, self._table.warfare, self._table.builds)
        return Ranking(table, self._library, self._seen, self._roles, self._names, others)

    def with_third(self) -> tuple[list[Suggestion], str | None, str]:
        """The heroes in the order to enter them, who is meant for the protected place if this
        turn has it, and why.

        Of two picked in one turn, it is the one the team would miss more: by what each adds to
        a team that has the other, what only it brings, and whose skills rest on it. How often
        it is banned at the end only decides between two who are about equal in that.
        """
        if not self._judge.safe_now or not self.found:
            return self.found, None, ""
        first, where = self.found[0], third_in_turn(self._table)
        if where is None or not self.found[1:]:
            return self.found, first.hero, self.why_third(first.hero, ())
        beside_first = self._after(first.hero, [
            s.hero for s in self.found[1:PARTNERS]]).found[0]
        second = self._judged[beside_first.hero]
        beside_second = self._after(second.hero, [first.hero]).found[0]
        third, other = sorted((first, second), key=lambda s: -self._missed(
            beside_first if s is second else beside_second,
            first.hero if s is second else second.hero))
        pair = [third, other] if where == 0 else [other, third]
        rest = [s for s in self.found if s is not first and s is not second]
        return [*pair, *rest], third.hero, self.why_third(third.hero, (other.hero,))

    def _missed(self, s: Suggestion, other: str) -> float:
        """What the team loses with it, and a little how likely that is."""
        rests = sum(points for points, _ in self._rests_on(s.hero, (other,)))
        proven = sum(s.points(basis) for basis in (*EVIDENCE, Basis.SKILLS))
        return max(1, proven + rests) * (0.5 + self._banned(s.hero))

    def _rests_on(self, hero: str, others: tuple[str, ...]) -> list[tuple[int, str]]:
        """What the team has only by this hero, the heaviest first, each as it is said."""
        names, team = self._names, (*self._table.picks[Side.MINE], *others)
        facts, found = self._roles.hero(hero), []
        roles = {one: self._roles.set(one) for one in (hero, *team)}
        only = []
        for need in NEEDS:
            if roles[hero] & set(need.roles) and not any(
                    roles[one] & set(need.roles) for one in team):
                left = sum(bool(self._roles.set(one) & set(need.roles)) for one in self._judged
                           if one not in (hero, *team))
                only.append((3 if left <= FEW else 2, need.name))
        if only:
            found.append((sum(points for points, _ in only),
                          f"Only it brings {listed(name for _, name in only)}"))
        if facts and revives(facts) and not any(
                (mate := self._roles.hero(one)) and revives(mate) for one in team):
            found.append((2, "Only it can revive your team"))
        if facts and (move := opening_move(facts)) and not any(
                (mate := self._roles.hero(one)) and opening_move(mate) for one in team):
            found.append((2, f"Your start rests on it: skill {move[0]} {move[1]}"))
        # Only what an ally waits for: what the hero itself gains is lost with it anyway.
        fed = [one for one in team if any(
            link.points > 0 and link.owner == one
            for link in self._roles.interplay.beside(hero, one))]
        if fed:
            found.append((len(fed), f"The skills of {listed(names[one] for one in fed)} work "
                          "with it"))
        return sorted(found, key=lambda entry: -entry[0])

    def _banned(self, hero: str) -> float:
        stats = self._seen.hero(hero)
        return stats.ban.value if stats and stats.ban and stats.ban.sample else USUAL_BAN

    def why_third(self, hero: str, others: tuple[str, ...]) -> str:
        said = [text for _, text in self._rests_on(hero, others)[:2]]
        if self._banned(hero) >= OFTEN_BANNED[-1][0]:
            said.append("Often banned at the end")
        return ". ".join([*(said or ["Your team would miss it most"]),
                          "The third pick gets Ban Protection."])
