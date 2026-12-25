"""What the Warfare Rule of a match changes for a hero and for a playstyle.

Everything here is derived from the rule's words and the skill texts and base roles in the
hero data. No results by rule are counted anywhere the app may read, so nothing here is
confirmed, and `DERIVED` says so. A hero no pattern fits is not judged, and a rule whose
words the app does not know changes nothing. Both teams are taken to be under the rule, so
the same finding holds for a hero of the opponent: a loss there is good news for the player.

Each pattern was compared with the texts of all heroes it finds and nearly finds; see
docs/warfare_rules.md.
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from draftiqe7.coach.roles import Role, RoleReader
from draftiqe7.draft.warfare import Kind, Meaning, Shown, meaning
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.roster import Playstyle

DERIVED = ("Derived from the rule's words and the skill texts, not from counted matches. Both "
           "teams are taken to be under the rule, though the notice names no side.")
MOST = 3  # one rule never counts more than this for a hero, as much as a chosen playstyle

# What the notices leave open, by the kind of rule: for whoever asks why.
OPEN = {
    Kind.BARRIER: "Unknown: how strong the barrier is, whether it can be dispelled, and whether "
                  "it adds to another one.",
    Kind.LESS_EVASION: "Unknown: whether the figure means points or a share of the hero's Evasion.",
    Kind.MORE_RESISTANCE: "Unknown: whether the figure means points or a share of the hero's own "
                          "Effect Resistance.",
}


@dataclass(frozen=True)
class Change:
    """One thing the rule changes for a hero."""

    points: int  # above 0: better in this match; below: worse
    text: str  # the reason in one short line
    why: str = ""  # the skill it rests on, in its own words


@dataclass(frozen=True)
class StyleChange:
    helps: bool
    text: str


_STYLES: dict[Kind, dict[Playstyle, StyleChange]] = {
    Kind.SOUL: {
        Playstyle.AGGRESSIVE_TEMPO: StyleChange(
            True, "A Soulburn for 10 Soul is ready in the first turn")},
    Kind.BARRIER: {
        Playstyle.AGGRESSIVE_TEMPO: StyleChange(
            False, "Barriers take damage in the turns that should decide the fight"),
        Playstyle.TANK_TURN_TWO: StyleChange(
            True, "Barriers help the team through the first turns")},
    Kind.MORE_RESISTANCE: {
        Playstyle.CONTROL: StyleChange(
            False, "Stuns, debuffs and lost Combat Readiness are resisted more often")},
}


@dataclass(frozen=True)
class _Said:
    """One sentence of a skill."""

    slot: int
    passive: bool
    text: str  # as it is written
    plain: str  # in small letters

    @property
    def why(self) -> str:
        words = self.text if len(self.text) <= 200 else self.text[:197] + "..."
        return f"Skill {self.slot}: {words}"


def _sentences(hero: Hero) -> Iterator[_Said]:
    for skill in hero.skills or ():
        for text in re.split(r"(?<=[.!:])\s+|\n+", skill.description or ""):
            if text := text.strip():
                yield _Said(skill.slot, bool(skill.passive), text,
                            text.casefold().replace("’", "'"))


# Evasion

_EVADES = re.compile(r"\bevad(?:es|ed|ing)\b")
_STEADY = re.compile(r"\bincreas\w* [^.]*\bevasion\b[^.]*\bby (?:an additional )?\d+%"
                     r"|\bevasion by \d+%")
_FOR_TURNS = re.compile(r"\bincreas\w* evasion\b[^.]*\bfor \d+ turns?")
_OF_ENEMY = re.compile(r"\bdecreas\w* (?:the )?(?:[\w']+ )?evasion\b")


def _less_evasion(hero: Hero, rule: Meaning, reader: RoleReader) -> Iterator[Change]:
    lowers = f"this match lowers it by {rule.amount}%"
    lives, turns = [], []
    for said in _sentences(hero):
        if _OF_ENEMY.search(said.plain):
            continue
        if _EVADES.search(said.plain) or _STEADY.search(said.plain):
            lives.append(said)
        elif _FOR_TURNS.search(said.plain):
            turns.append(said)
    if strikes := next((said for said in lives if _EVADES.search(said.plain)), None):
        yield Change(-3, f"Gains from evading, and {lowers}", strikes.why)
    elif lives:
        yield Change(-2, f"Lives on Evasion, and {lowers}", lives[0].why)
    elif turns:
        yield Change(-1, f"Evades for some turns, and {lowers}", turns[0].why)


# Effect Resistance

_IGNORES = re.compile(r"\bignor(?:e|es|ing) effect re\w+")  # the texts misspell the rest
_ALWAYS = re.compile(r"ignores? effect re\w+\.?")


def _cost(soulburn: str) -> int | None:
    found = re.search(r"\(-(\d+) souls?\)", soulburn, re.IGNORECASE)
    return int(found[1]) if found else None


def _more_resistance(hero: Hero, rule: Meaning, reader: RoleReader) -> Iterator[Change]:
    roles = {finding.role: finding.why for finding in reader.of(hero.id)}
    reasons = [roles[role] for role in (Role.CONTROL, Role.DEBUFFER) if role in roles]
    # The skills whose effects make the hero one. Without a number several share in it.
    slots = {int(slot) for reason in reasons for slot in re.findall(r"\bSkill (\d)", reason)}

    def matters(slot: int) -> bool:
        return bool(reasons) and (not slots or slot in slots)

    # Only the active skills after the first: on a passive or basic one it concerns a side
    # effect, such as dispelling immortality, and says nothing about the hero's worth.
    said = [one for one in _sentences(hero)
            if _IGNORES.search(one.plain) and one.slot > 1 and not one.passive]
    always = next((one for one in said if _ALWAYS.fullmatch(one.plain) and matters(one.slot)),
                  None)
    if always:
        yield Change(2, f"Skill {always.slot} ignores Effect Resistance, which is higher now",
                     always.why)
        return
    under = [one for one in said if not _ALWAYS.fullmatch(one.plain)]
    burns = [skill.slot for skill in hero.skills or ()
             if _IGNORES.search((skill.soulburn or "").casefold())]
    if not reasons:
        if under:
            yield Change(1, f"Skill {under[0].slot} can ignore Effect Resistance, which is "
                            "higher now", under[0].why)
        return
    points = -1 if {Role.DAMAGE, Role.BRUISER} & roles.keys() else -2
    # Under a condition, or with a Soulburn, its effects still land.
    unless = next((slot for slot in (*(one.slot for one in under), *burns) if matters(slot)), None)
    if unless is not None:
        points += 1
    if points:
        yield Change(points, "Its stuns or debuffs are resisted more often"
                     + (f", unless skill {unless} ignores it" if unless is not None else ""),
                     " ".join((*reasons, *(one.why for one in under[:1]))))


# Soul

_NEEDS_SOUL = re.compile(r"\bwhen soul is (\d+) or higher\b")
_TAKES_SOUL = re.compile(r"\b\d+ soul removal\b|\bremov(?:es|ing) \d+ soul\b")
# What makes a Soulburn in the first turn worth more than some damage.
_BURNS = ((2, re.compile(r"\bgrants? an extra turn\b"), "an extra turn"),
          (1, re.compile(r"\bgrants? an extra attack\b"), "an extra attack"),
          (1, _IGNORES, "an effect that ignores Effect Resistance"),
          (1, re.compile(r"\bcooldowns? (?:is |are )?decreased\b"), "a shorter cooldown"))


def _soul(hero: Hero, rule: Meaning, reader: RoleReader) -> Iterator[Change]:
    for said in _sentences(hero):
        if (needed := _NEEDS_SOUL.search(said.plain)) and int(needed[1]) <= rule.amount:
            yield Change(2, f"Needs {needed[1]} Soul for an effect, and has it from the start",
                         said.why)
        elif _TAKES_SOUL.search(said.plain):
            yield Change(1, "Can take the Soul away that the opponent starts with", said.why)
    best: Change | None = None
    for skill in hero.skills or ():
        text = skill.soulburn or ""
        cost = _cost(text)
        if cost is None or cost > rule.amount:
            continue
        for points, pattern, name in _BURNS:
            if pattern.search(text.casefold()) and (best is None or points > best.points):
                best = Change(points, f"The first Soul pays for {name}",
                              f"Skill {skill.slot}, Soulburn: {' '.join(text.split())}")
    if best:
        yield best


# A barrier for everybody. "Multilayer Barrier" and "Mana Barrier" are something else.

_AGAINST_BARRIER = re.compile(r"\bwhen the (?:target|enemy) is granted a barrier\b")
_OWN_BARRIER = re.compile(r"\bwhen (?:the caster is )?granted a barrier\b")
_INVERTS = re.compile(r"\bbarrier inversion\b")


def _barrier(hero: Hero, rule: Meaning, reader: RoleReader) -> Iterator[Change]:
    for pattern, points, text in (
            (_AGAINST_BARRIER, 2, "Is stronger against a barrier, and all start with one"),
            (_INVERTS, 2, "Turns barriers against their owners, and all start with one"),
            (_OWN_BARRIER, 1, "Is stronger with a barrier, and starts with one")):
        if said := next((s for s in _sentences(hero) if pattern.search(s.plain)), None):
            yield Change(points, text, said.why)


_READERS: dict[Kind, Callable[[Hero, Meaning, RoleReader], Iterator[Change]]] = {
    Kind.SOUL: _soul, Kind.BARRIER: _barrier, Kind.LESS_EVASION: _less_evasion,
    Kind.MORE_RESISTANCE: _more_resistance}


def changes(hero: Hero, rule: Shown | None, reader: RoleReader) -> tuple[Change, ...]:
    """What the rule changes for this hero, the weightiest first."""
    known = meaning(rule.wording) if rule else None
    if known is None:
        return ()
    found: dict[str, Change] = {}
    for change in _READERS[known.kind](hero, known, reader):
        found.setdefault(change.text, change)
    return tuple(sorted(found.values(), key=lambda change: -abs(change.points)))


class WarfareEffects:
    """The rule of one match for all heroes. Make a new one when the rule changes."""

    def __init__(self, rule: Shown | None, catalog: HeroCatalog, reader: RoleReader) -> None:
        self.rule = rule
        self.meaning = meaning(rule.wording) if rule else None
        self._found = {} if self.meaning is None else {
            hero.id: found for hero in catalog.heroes
            if (found := changes(hero, rule, reader))}

    @property
    def understood(self) -> bool:
        """False for no rule and for one whose words the app does not know."""
        return self.meaning is not None

    @property
    def about(self) -> str:
        """What to say with the advice: how sure it is, or that the rule does not count."""
        if self.rule is None:
            return ""
        if self.meaning is None:
            return "The app does not know what this rule does to heroes, so it counts nothing."
        return " ".join(filter(None, (DERIVED, OPEN.get(self.meaning.kind))))

    def of(self, hero_id: str) -> tuple[Change, ...]:
        """Empty: nothing is known to change. That is no proof that nothing does."""
        return self._found.get(hero_id, ())

    def points(self, hero_id: str) -> int:
        """All changes together, at most MOST each way."""
        return max(-MOST, min(MOST, sum(change.points for change in self.of(hero_id))))

    @property
    def heroes(self) -> dict[str, tuple[Change, ...]]:
        """Everybody it touches."""
        return dict(self._found)

    def styles(self) -> dict[Playstyle, StyleChange]:
        """The playstyles it helps or hinders. One that is missing is not known to change."""
        return dict(_STYLES.get(self.meaning.kind, {})) if self.meaning else {}
