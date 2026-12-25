"""Rules that hold for every fight, as far as advice rests on them: docs/battle_rules.md.

Who is certain to move first, and which element is weak against which.
"""

from collections.abc import Iterable, Mapping

from draftiqe7.models.hero import Hero

# Everybody starts with 0 to 5% Combat Readiness by chance. With less than this much more Speed
# nobody can say who moves first.
CERTAINLY_FASTER = 1 / 0.95

# Who has the advantage over whom. Light and Dark have it over each other, so neither is weak.
_BEATS = {
    "Fire": {"Earth", "Aether"}, "Earth": {"Ice", "Aether"}, "Ice": {"Fire", "Aether"},
    "Light": {"Dark"}, "Dark": {"Light"}, "Aether": {"Light", "Dark"},
}
ELEMENTS = tuple(_BEATS)
WEAK_ELEMENT = "A hero with the weaker element often misses, and a miss places no debuff."
FRENZY = ("Battle Frenzy, World Arena: when a fight drags on, everybody deals more damage, while "
          "maximum Health, healing and barriers go down. In the last published table, of January "
          "2024, that began at about turn 26; whether it still holds is not known.")


def certainly_faster(speed: float, other: float) -> bool:
    return speed > other * CERTAINLY_FASTER


def beats(element: str, other: str) -> bool:
    return other in _BEATS.get(element, ())


def strong_element(hero: Hero, target: Hero) -> bool:
    return beats(hero.element, target.element)


def weak_element(hero: Hero, target: Hero) -> bool:
    """Whether the hero is at a disadvantage when it attacks the target. Unknown is no."""
    return strong_element(target, hero) and not strong_element(hero, target)


def turn_order(speeds: Mapping[str, float]) -> tuple[tuple[str, ...], ...]:
    """The heroes by Speed, fastest first. Those too close to tell apart stand together."""
    groups: list[list[str]] = []
    for hero in sorted(speeds, key=lambda one: -speeds[one]):
        if groups and not certainly_faster(speeds[groups[-1][-1]], speeds[hero]):
            groups[-1].append(hero)
        else:
            groups.append([hero])
    return tuple(map(tuple, groups))


def either(names: Iterable[str]) -> str:
    return " or ".join(names)
