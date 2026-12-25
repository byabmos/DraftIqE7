"""What two heroes' skills do to each other, read from the skill texts before the pick is made.

Three questions: whose passive does a hero set off on the other side, whom does it feed on its
own side, and whom does it hold back there. `passives` reads the texts; this module only asks
who does what a text waits for. Counted matches hold all of it already, so a finding counts only
where the matches of the two say nothing clear (`weighed`).
"""

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace

from draftiqe7.coach.model import Basis, Reason
from draftiqe7.coach.passives import (
    Reaction,
    attacks_all,
    makes_immortal,
    pushes,
    revives,
    sentences,
    set_off,
    skill_without_attack,
    strikes_back,
    takes_extra_turns,
)
from draftiqe7.coach.roles import Role, opening_move
from draftiqe7.models.hero import Hero

FORBIDS = 9  # the weight of a passive that takes something away altogether
MOST = 3  # what all findings about one hero count together, each way


@dataclass(frozen=True)
class Link:
    text: str
    why: str  # the sentence of the skill
    points: int
    plain: str = ""  # as it is said on a card
    owner: str = ""  # whose skill it is


_ELEMENTS = r"(?:fire|ice|earth|light|dark|aether)"

# On one's own side: what a passive waits for, who does it, and how it is said.
_FED: tuple[tuple[str, Callable[[Hero], object], str], ...] = (
    (r"^after an ally (?:except for the caster )?uses an attack that targets all enemies\b",
     attacks_all, "An attack on all enemies by {ally} sets off {hero}."),
    (r"^after an ally (?:except for the caster )?uses a non-attack skill\b",
     skill_without_attack, "A skill of {ally} that attacks nobody sets off {hero}."),
    (r"^at the start of an ally's extra turn\b", takes_extra_turns,
     "An Extra Turn of {ally} helps {hero}."),
)
_WANTS_ELEMENT = re.compile(
    rf"\b({_ELEMENTS})(?: and ({_ELEMENTS}))? elemental (?:ally uses a skill|allies' turns)")
_WANTS_DEBUFFS = re.compile(
    r"^after an ally (?:except for the caster )?attacks, (?:when|if) the target has a debuff\b|"
    r"^after an ally uses a skill, for each debuff inflicted\b")
_WANTS_HERO = re.compile(r"^when (.+?) is on the ally team\b")

# On one's own side: what a rule for all heroes takes from an ally.
_SPOILT: tuple[tuple[str, Callable[[Hero], object], str, int], ...] = (
    (r"\ball heroes except for the caster cannot counterattack", strikes_back,
     "{ally} cannot counterattack beside {hero}.", 2),
    (r"\b(?:allies and enemies|all heroes) cannot revive\b", revives,
     "{ally} cannot revive anybody beside {hero}.", 2),
    (r"\ball heroes [^.]*\bcannot be granted immortality", makes_immortal,
     "{ally} cannot grant Immortality beside {hero}.", 2),
    (r"\bspeed of all heroes except for the caster is limited\b", opening_move,
     "{hero} also keeps {ally} slower.", 1),
    (r"\bcombat readiness increase effects of all heroes by 100%", pushes,
     "{hero} can also stop the Combat Readiness {ally} gives.", 1),
)


class Interplay:
    """Asked for every hero in every step, so each text is read only once."""

    def __init__(self, heroes: Mapping[str, Hero],
                 roles: Callable[[str], frozenset[Role]]) -> None:
        self._heroes, self._roles = heroes, roles
        self._reactions: dict[str, tuple[Reaction, ...]] = {}
        self._does: dict[tuple[Callable, str], bool] = {}
        self._waits: dict[str, tuple[tuple[str, Callable[[str], bool], str, int], ...]] = {}

    def _doing(self, what: Callable[[Hero], object], hero: str) -> bool:
        key = what, hero
        if key not in self._does:
            self._does[key] = bool(what(self._heroes[hero]))
        return self._does[key]

    def reacts(self, owner: str, doer: str) -> Link | None:
        """What `owner`, on the other side, gets out of what `doer` does. The strongest only."""
        if owner not in self._heroes or doer not in self._heroes:
            return None
        if owner not in self._reactions:
            self._reactions[owner] = set_off(self._heroes[owner])
        for reaction in self._reactions[owner]:
            # What any team sets off says nothing about this hero.
            if reaction.needs is not None and self._doing(reaction.needs, doer):
                name = self._heroes[doer].name
                return Link(reaction.text.format(enemy=self._heroes[owner].name, mine=name),
                            reaction.why, 2 if reaction.weight >= FORBIDS else 1,
                            f"Its skills hold {name} back" if reaction.weight >= FORBIDS
                            else f"Its skills punish {name}", owner)
        return None

    def beside(self, one: str, other: str) -> tuple[Link, ...]:
        """What two heroes of one team do for or to each other, seen from `one`."""
        if one not in self._heroes or other not in self._heroes:
            return ()
        found = []
        for hero, ally in ((one, other), (other, one)):
            for said, does, why, points in self._waiting(hero):
                if does(ally):
                    names = {"hero": self._heroes[hero].name, "ally": self._heroes[ally].name}
                    mate = self._heroes[other].name
                    found.append(Link(
                        said.format(**names), why, points,
                        "" if points < 0 else f"Its skills work with your {mate}", hero))
                    break  # one of each is enough
        return tuple(found)

    def _waiting(self, hero: str) -> tuple[tuple[str, Callable[[str], bool], str, int], ...]:
        """What an ally has to do so that something happens at this hero."""
        if hero not in self._waits:
            self._waits[hero] = tuple(self._read(self._heroes[hero]))
        return self._waits[hero]

    def _read(self, hero: Hero):
        def doing(what):
            return lambda ally: self._doing(what, ally)

        spoils, feeds = [], []
        for skill, quote, text in sentences(hero):
            why = f"Skill {skill.slot}: {quote}"
            spoils += [(said, doing(who), why, -cost)
                       for pattern, who, said, cost in _SPOILT if re.search(pattern, text)]
            feeds += [(said, doing(who), why, 1)
                      for pattern, who, said in _FED if re.search(pattern, text)]
            if match := _WANTS_ELEMENT.search(text):
                wanted = {element.capitalize() for element in match.groups() if element}
                feeds.append(("{hero} gets stronger with {ally}, by the element.",
                              lambda ally, wanted=wanted: self._heroes[ally].element in wanted,
                              why, 1))
            if _WANTS_DEBUFFS.search(text):
                feeds.append(("Debuffs from {ally} set off {hero}.",
                              lambda ally: Role.DEBUFFER in self._roles(ally), why, 1))
            if match := _WANTS_HERO.search(text):
                feeds.append(("{hero} and {ally} fight as a pair.", lambda ally, name=match[1]:
                              self._heroes[ally].name.casefold() == name, why, 1))
        return [*spoils, *feeds]


def weighed(found: Iterable[tuple[Link | None, int, float | None, str]]
            ) -> tuple[list[Reason], list[Reason]]:
    """The findings about one hero as reasons for it and against it. Each comes with whether it
    is good (1) or bad (-1) news, how the matches of the two clearly went for the hero, above or
    below 0, or None if they say nothing clear, and who the other is."""
    good, bad = [], []
    for link, sign, went, other in found:
        if link is None:
            continue
        points = sign * link.points
        if went is not None and went * points < 0:
            continue  # what happened says otherwise
        (good if points > 0 else bad).append(Reason(
            Basis.SKILLS, link.text + (
                "" if went is None else " The counted matches hold that already."),
            points if went is None else 0, (other,), why=link.why, brief=link.text,
            plain=link.plain if points > 0 else ""))
    return _limited(good), _limited(bad)


def _limited(reasons: list[Reason]) -> list[Reason]:
    """At most MOST points together, the strongest first."""
    left, found = MOST, []
    for reason in sorted(reasons, key=lambda r: -abs(r.points)):
        points = min(left, abs(reason.points))
        left -= points
        found.append(replace(reason, points=points if reason.points > 0 else -points))
    return found
