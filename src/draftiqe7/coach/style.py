"""How the opponent seems to want to win, read from what they pick and ban.

It uses the same roles as the player's own styles (`WANTED` in shape.py). Each pick speaks for
the styles that want its roles, by how rare those roles are among the heroes usually picked, and
against the others. A ban speaks for a style if the banned hero does better against the heroes of
that style than against others. This is a guess about people: docs/coach.md says how often it
was right.
"""

import math
from collections.abc import Iterable
from functools import cached_property

from draftiqe7.coach.evidence import STEPS, Observations, listed
from draftiqe7.coach.model import Point, StyleGuess
from draftiqe7.coach.shape import NEEDS, STYLE_NAMES, WANTED, Roles, missing
from draftiqe7.draft.state import Draft, Kind, Side
from draftiqe7.knowledge.entries import Confidence
from draftiqe7.roster import Playstyle

USUAL = 80  # how many of the most picked heroes a hero is held against
LEAST_MET, LEAST_FIT = 20, 8  # of them, and of those who fit a style, before that says something
ON_PURPOSE = 0.4  # share of picks somebody with a style is taken to choose for it
NO_STYLE = 2.0  # how much likelier than any one style it is that there is none
PROTECTED = 1.5  # the pick that cannot be banned is the one a team stands on
BAN = 3.0  # what a ban says: 0.3 for a hero who beats a tenth more of the style than of all
MOST_BAN = 0.3
SAID = ((0.65, Confidence.HIGH), (0.5, Confidence.MEDIUM), (0.35, Confidence.LOW))
SURE_FROM = 4  # picks, before the guess is called sure
NEAR = 0.8  # a second style as likely as this, compared with the first, is named too


class StyleReader:
    """Prepared once for a set of statistics."""

    def __init__(self, roles: Roles, seen: Observations, heroes: Iterable[str]) -> None:
        self._roles, self._seen = roles, seen
        self._heroes = frozenset(heroes)
        self._ban: dict[str, dict[Playstyle, tuple[float, int, int]]] = {}

    @cached_property
    def _usual(self) -> tuple[str, ...]:
        return tuple(hero for hero in self._seen.popular(USUAL) if hero in self._heroes)

    @cached_property
    def _share(self) -> dict[Playstyle, float]:
        """The part of the usual picks that fits each style. Without counted picks every hero
        counts the same."""
        weight = {hero: self._seen.popularity(hero) for hero in self._usual}
        if not sum(weight.values()):
            weight = dict.fromkeys(self._heroes, 1.0)
        every = sum(weight.values()) or 1.0
        return {style: min(0.95, max(0.05, sum(
            much for hero, much in weight.items() if self.fits(hero, style)) / every))
            for style in WANTED}

    def fits(self, hero: str, style: Playstyle) -> bool:
        return bool(self._roles.set(hero) & set(WANTED.get(style, ())))

    def breaks(self, hero: str) -> dict[Playstyle, tuple[float, int, int]]:
        """For each style how much more of its usual heroes this one clearly beats than of all,
        how many that are, and of how many. Empty: too few matches."""
        if hero not in self._ban:
            met = {other: pair for other in self._usual if other != hero
                   and (pair := self._seen.matchup(hero, other, clear=False))}
            beaten = {other for other, pair in met.items() if self._seen.clear(pair)
                      and self._seen.effect(pair) >= STEPS[-1][0]}
            found = {}
            for style in WANTED if len(met) >= LEAST_MET else ():
                group = {other for other in met if self.fits(other, style)}
                if len(group) >= LEAST_FIT:
                    hit = len(beaten & group)
                    found[style] = hit / len(group) - len(beaten) / len(met), hit, len(group)
            self._ban[hero] = found
        return self._ban[hero]

    def guess(self, draft: Draft, side: Side = Side.THEIRS) -> StyleGuess | None:
        """From the second pick on. None: nothing stands out."""
        picks, safe = draft.picks(side), draft.protected(side)
        known = [hero for hero in picks if self._roles.set(hero)]
        if len(known) < 2:
            return None
        bans = [*draft.chosen(Kind.PRE_BAN, side), *draft.chosen(Kind.FINAL_BAN, side)]
        likely = {}
        for style in WANTED:
            usual = self._share[style]
            meant = usual + (1 - usual) * ON_PURPOSE
            points = sum((PROTECTED if hero in safe else 1.0) * math.log(
                meant / usual if self.fits(hero, style) else (1 - meant) / (1 - usual))
                for hero in known)
            points += sum(max(-MOST_BAN, min(MOST_BAN, BAN * self.breaks(hero)[style][0]))
                          for hero in bans if style in self.breaks(hero))
            likely[style] = math.exp(points)
        every = sum(likely.values()) + NO_STYLE
        first, second = sorted(likely, key=lambda style: -likely[style])[:2]
        sure = next((confidence for least, confidence in SAID if likely[first] / every >= least),
                    None)
        if sure is None:
            return self._balanced(known)
        if sure is Confidence.HIGH and len(known) < SURE_FROM:
            sure = Confidence.MEDIUM
        styles = (first, second) if likely[second] >= NEAR * likely[first] else (first,)
        why = *self._why_picks(known, safe, first), *self._why_bans(bans, first)
        return StyleGuess(styles, "Looks like " + " or ".join(STYLE_NAMES[s] for s in styles),
                          sure, why)

    def _balanced(self, picks: list[str]) -> StyleGuess | None:
        if len(picks) < SURE_FROM or missing(picks, self._roles):
            return None
        return StyleGuess(
            (Playstyle.STANDARD,), f"Looks like {STYLE_NAMES[Playstyle.STANDARD]}", Confidence.LOW,
            tuple(Point(next(hero for hero in picks if self._roles.set(hero) & set(need.roles)),
                        f"Brings {need.name}", False, "No other style stands out.")
                  for need in NEEDS))

    def _why_picks(self, picks: list[str], safe: tuple[str, ...], style: Playstyle
                   ) -> list[Point]:
        found = []
        for hero in picks:
            fitting = [f for f in self._roles.of(hero) if f.role in WANTED[style]]
            if fitting:
                text = listed(f.role.value for f in fitting).capitalize()
                found.append(Point(hero, text + (", with Ban Protection" if hero in safe else ""),
                                   False, " ".join(f.why for f in fitting)))
        return found

    def _why_bans(self, bans: list[str], style: Playstyle) -> list[Point]:
        found = []
        for hero in dict.fromkeys(bans):
            more, hit, of = self.breaks(hero).get(style, (0.0, 0, 0))
            if more >= MOST_BAN / BAN / 2:
                found.append(Point(
                    hero, f"They banned it: it is strong against {STYLE_NAMES[style]}", False,
                    f"It clearly did better against {hit} of {of} usual heroes of that style, more "
                    f"than against others, among {self._seen.players.lower()}."))
        return found
