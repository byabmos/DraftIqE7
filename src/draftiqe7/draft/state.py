"""One draft as a record that never changes: every step gives a new one.

It knows the rules but no screen, no heroes' data and no advice, so every
situation can be tested by itself.
"""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum

from draftiqe7.draft.mock_battle import Round
from draftiqe7.draft.rules import FIRST, Rule, RuleSet, Trust
from draftiqe7.draft.warfare import NONE_SHOWN, Match, Shown, may_apply

SCHEMA_VERSION = 1


class DraftError(ValueError):
    pass


class Side(StrEnum):
    MINE = "mine"
    THEIRS = "theirs"

    @property
    def other(self) -> "Side":
        return Side.THEIRS if self is Side.MINE else Side.MINE


class Kind(StrEnum):
    PRE_BAN = "pre_ban"
    PICK = "pick"
    FINAL_BAN = "final_ban"


class Severity(StrEnum):
    BLOCKED = "blocked"  # makes no sense, or breaks a verified rule
    WARNING = "warning"  # breaks a rule that is not verified yet
    NOTE = "note"


@dataclass(frozen=True)
class Action:
    kind: Kind
    side: Side  # who does it
    hero: str


@dataclass(frozen=True)
class Problem:
    severity: Severity
    message: str
    rule: str | None = None  # the rule it is about, if any
    brief: str = ""  # in a few words, for a list

    @property
    def about_hero(self) -> bool:
        """False if every other hero would have the same problem at this point."""
        return self.rule not in {
            "pick_order", "pre_bans_champion_up", "pre_bans_below_champion", "final_bans"}


@dataclass(frozen=True)
class Turn:
    """What is expected next. For pre-bans both sides act at once, so side is None."""

    kind: Kind
    side: Side | None
    left: int  # heroes still to choose in this turn


class IllegalAction(DraftError):
    def __init__(self, problems: list[Problem]) -> None:
        # Said once, however many later steps it would concern.
        super().__init__(" ".join(dict.fromkeys(problem.message for problem in problems)))
        self.problems = problems


@dataclass(frozen=True)
class Draft:
    rules: RuleSet  # the ones it started with, for good
    first: Side  # who picks first
    league: str | None = None
    actions: tuple[Action, ...] = ()
    undone: tuple[Action, ...] = ()  # newest last
    warfare: Shown | None = None  # what the player answered; None: not asked or not answered
    match: Match = Match.RANKED
    mock: Round | None = None  # of a Mock Battle; `rules` are then those of this round
    # The class of each hero, for No Duplicate Classes. It is hero data and not stored: whoever
    # shows the draft gives it. Without it nothing is said about classes.
    classes: Mapping[str, str | None] = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def for_round(cls, round_: Round, ranked: RuleSet, league: str | None = None,
                  classes: Mapping[str, str | None] | None = None) -> "Draft":
        """An empty draft for this round of a Mock Battle."""
        return cls(round_.rules(ranked), Side.MINE, league, match=Match.MOCK, mock=round_,
                   warfare=None if round_.room.warfare else NONE_SHOWN, classes=classes or {})

    def under(self, round_: Round, ranked: RuleSet) -> "Draft":
        """The same steps after the options of the room were corrected. A step that does not
        fit them stays and is marked."""
        warfare = self.warfare if self.warfare != NONE_SHOWN else None
        return replace(self, rules=round_.rules(ranked), mock=round_,
                       warfare=warfare if round_.room.warfare else NONE_SHOWN)

    def __post_init__(self) -> None:
        self.rules.pre_bans(self.league)  # refuses an unknown league

    # What has happened

    def chosen(self, kind: Kind, side: Side) -> tuple[str, ...]:
        return tuple(a.hero for a in self.actions if a.kind is kind and a.side is side)

    def picks(self, side: Side) -> tuple[str, ...]:
        """In pick order: the position decides which one is protected."""
        return self.chosen(Kind.PICK, side)

    def pre_banned(self) -> frozenset[str]:
        return frozenset(a.hero for a in self.actions if a.kind is Kind.PRE_BAN)

    def barred(self) -> dict[str, str]:
        """Heroes neither side can choose because of an earlier round, each with the reason.
        Empty in a Rank Battle. Those pre-banned in this round are not among them."""
        return self.mock.lunatic_ban_list | self.mock.earlier_pre_bans if self.mock else {}

    def lineup(self, side: Side) -> tuple[str, ...]:
        """The heroes that fight: the picks without those the other side banned."""
        banned = self.chosen(Kind.FINAL_BAN, side.other)
        return tuple(hero for hero in self.picks(side) if hero not in banned)

    def protected(self, side: Side) -> tuple[str, ...]:
        """Picks of this side that the other cannot ban."""
        places = self.rules["protected_picks"].value or []
        return tuple(h for place, h in enumerate(self.picks(side), 1) if place in places)

    # The Warfare Rule, which changes the fight and no step of the draft

    @property
    def may_have_warfare(self) -> bool:
        """Whether this match can have a rule. In ranked never below Champion.

        A Mock Battle whose room has the rules switched off is stored as NONE_SHOWN.
        """
        return may_apply(self.league, self.rules.leagues, self.match,
                         switched_on=self.warfare != NONE_SHOWN)

    @property
    def warfare_rule(self) -> Shown | None:
        """The rule that counts for advice, if there is one and this match can have it."""
        rule = self.warfare
        return rule if rule is not None and rule.is_rule and self.may_have_warfare else None

    # What comes next

    def _owner(self, who: str) -> Side:
        return self.first if who == FIRST else self.first.other

    def _open_places(self) -> list[Side]:
        """Sides that still have to pick, in order, whatever was entered so far."""
        done = {side: len(self.picks(side)) for side in Side}
        places = []
        for who in self.rules.order:
            side = self._owner(who)
            if done[side]:
                done[side] -= 1
            else:
                places.append(side)
        return places

    def turn(self) -> Turn | None:
        """The next step by the rules, or None when the draft is finished."""
        places = self._open_places()
        if places:
            started = len(places) < len(self.rules.order)
            wanted = self.rules.pre_bans(self.league).value
            if not started and wanted:
                left = sum(max(0, wanted - len(self.chosen(Kind.PRE_BAN, s))) for s in Side)
                if left:
                    return Turn(Kind.PRE_BAN, None, left)
            side = places[0]
            run = next((n for n, other in enumerate(places) if other is not side), len(places))
            return Turn(Kind.PICK, side, run)
        allowed = self.rules["final_bans"].value or 0
        waiting = {side: allowed - len(self.chosen(Kind.FINAL_BAN, side)) for side in Side}
        left = {side: count for side, count in waiting.items() if count > 0}
        if not left:
            return None
        return Turn(Kind.FINAL_BAN, next(iter(left)) if len(left) == 1 else None,
                    sum(left.values()))

    @property
    def finished(self) -> bool:
        return self.turn() is None

    # Whether something is allowed

    def check(self, action: Action) -> list[Problem]:
        """Everything wrong with doing this now. Empty means it follows the rules."""
        if not action.hero:
            return [Problem(Severity.BLOCKED, "No hero was named.")]
        look = {Kind.PRE_BAN: self._check_pre_ban, Kind.PICK: self._check_pick,
                Kind.FINAL_BAN: self._check_final_ban}
        return look[action.kind](action)

    @staticmethod
    def _broken(rule: Rule, message: str, brief: str = "") -> Problem:
        severity = Severity.BLOCKED if rule.enforced else Severity.WARNING
        if rule.trust is Trust.OFFICIAL:
            message += " This rule is official but not checked in the game yet."
        elif not rule.enforced:
            message += " This rule is not confirmed yet."
        return Problem(severity, message, rule.name, brief)

    def _banned_before(self, hero: str) -> list[Problem]:
        """For the season, or in an earlier round of a Mock Battle."""
        found, rule = [], self.rules["season_banned_heroes"]
        if hero in (rule.value or []):
            found.append(self._broken(rule, "This hero is banned for the whole season."))
        for name in ("earlier_pre_bans", "lunatic_ban_list"):
            if name in self.rules.rules and hero in self.rules[name].value:
                why = self.rules[name].value[hero]
                return [*found, self._broken(self.rules[name], f"{why}.", why)]
        return found

    def _class_taken(self, action: Action) -> list[Problem]:
        """In No Duplicate Classes, whether the team has a hero of this class."""
        own = self.classes.get(action.hero)
        if own is None or "different_classes" not in self.rules.rules or not any(
                self.classes.get(hero) == own for hero in self.picks(action.side)):
            return []
        return [self._broken(self.rules["different_classes"],
                             f"This team already has the class {own}.", "Class already picked")]

    def _check_pre_ban(self, action: Action) -> list[Problem]:
        found = []
        own = self.chosen(Kind.PRE_BAN, action.side)
        if action.hero in own:
            return [Problem(Severity.BLOCKED, "This side has pre-banned that hero already.")]
        rule = self.rules.pre_bans(self.league)
        if rule.value is not None and len(own) >= rule.value:
            found.append(self._broken(rule, f"Each side has {rule.value} pre-bans."))
        may_match = self.rules["pre_bans_may_match"]
        if may_match.value is False and action.hero in self.pre_banned():
            found.append(self._broken(may_match, "The other side has pre-banned that hero."))
        unavailable = self.rules["pre_banned_unavailable"]
        if unavailable.value and any(action.hero in self.picks(side) for side in Side):
            found.append(self._broken(unavailable, "That hero has been picked."))
        elif any(self.picks(side) for side in Side):
            found.append(Problem(Severity.NOTE, "Pre-bans come before the picks."))
        return found + self._banned_before(action.hero)

    def _check_pick(self, action: Action) -> list[Problem]:
        own = self.picks(action.side)
        if action.hero in own:
            return [Problem(Severity.BLOCKED, "This side has picked that hero already.")]
        if len(own) >= self.rules.team_size:
            return [Problem(Severity.BLOCKED, f"This side has its {len(own)} picks.")]
        if any(a.kind is Kind.FINAL_BAN for a in self.actions):
            return [Problem(Severity.BLOCKED, "The final bans have begun.")]
        found = []
        order = self.rules["pick_order"]  # unknown: both choose at the same time
        if order.trust is not Trust.UNKNOWN and self._open_places()[0] is not action.side:
            found.append(self._broken(order, "It is the other side's turn."))
        unavailable = self.rules["pre_banned_unavailable"]
        if unavailable.value and action.hero in self.pre_banned():
            found.append(self._broken(unavailable, "That hero was pre-banned."))
        both = self.rules["same_hero_both_sides"]
        if both.value is False and action.hero in self.picks(action.side.other):
            found.append(self._broken(both, "The other side has picked that hero."))
        return found + self._class_taken(action) + self._banned_before(action.hero)

    def _check_final_ban(self, action: Action) -> list[Problem]:
        target = action.side.other
        if self._open_places():
            return [Problem(Severity.BLOCKED, "The final ban comes after all picks.")]
        if action.hero not in self.picks(target):
            return [Problem(Severity.BLOCKED, "Only a hero the other side picked can be banned.")]
        own = self.chosen(Kind.FINAL_BAN, action.side)
        if action.hero in own:
            return [Problem(Severity.BLOCKED, "This side has banned that hero already.")]
        found = []
        rule = self.rules["final_bans"]
        if rule.value is not None and len(own) >= rule.value:
            found.append(self._broken(rule, f"Each side has {rule.value} final ban."))
        if action.hero in self.protected(target):
            found.append(self._broken(
                self.rules["protected_picks"], "That pick is protected and cannot be banned."))
        return found

    def legal(self, kind: Kind, side: Side, heroes: Iterable[str]) -> list[str]:
        """The heroes this side could choose now without breaking any rule.

        Unconfirmed rules count too: advice must never suggest a doubtful step.
        """
        return [hero for hero in heroes if not any(
            problem.severity is not Severity.NOTE
            for problem in self.check(Action(kind, side, hero)))]

    def problems(self) -> list[tuple[int, Problem]]:
        """What is wrong with the draft as entered, by position."""
        found, so_far = [], replace(self, actions=(), undone=())
        for place, action in enumerate(self.actions):
            found += [(place, problem) for problem in so_far.check(action)]
            so_far = replace(so_far, actions=(*so_far.actions, action))
        return found

    # Changing it

    def add(self, action: Action) -> "Draft":
        blocked = [p for p in self.check(action) if p.severity is Severity.BLOCKED]
        if blocked:
            raise IllegalAction(blocked)
        return replace(self, actions=(*self.actions, action), undone=())

    def undo(self) -> "Draft":
        if not self.actions:
            return self
        return replace(self, actions=self.actions[:-1], undone=(*self.undone, self.actions[-1]))

    def redo(self) -> "Draft":
        if not self.undone:
            return self
        return replace(self, actions=(*self.actions, self.undone[-1]), undone=self.undone[:-1])

    def correct(self, place: int, hero: str) -> "Draft":
        """Another hero at one place, for example after a wrong tap many steps ago.

        A final ban of the wrong hero moves to the right one. Naming another pick swaps
        the two: on the same side their order decides which is protected, and across the
        sides the two heroes were entered the wrong way round. Neither could be put right
        alone, because a hero can be picked only once.
        Refused if anything else after it would then make no sense.
        """
        if not 0 <= place < len(self.actions):
            raise DraftError("There is no such step")
        actions = list(self.actions)
        wrong = actions[place]
        if wrong.kind is Kind.PRE_BAN and self.rules["pre_banned_unavailable"].enforced and any(
                hero in self.picks(side) for side in Side):
            raise IllegalAction([Problem(
                Severity.BLOCKED, "That hero has been picked. Correct the pick first.",
                "pre_banned_unavailable")])
        if (wrong.kind is Kind.PICK and hero in self.picks(wrong.side.other)
                and self.rules["same_hero_both_sides"].enforced):
            other = {wrong.hero: hero, hero: wrong.hero}
            return self._changed([a if a.kind is Kind.PRE_BAN
                                  else replace(a, hero=other.get(a.hero, a.hero))
                                  for a in actions])
        actions[place] = replace(wrong, hero=hero)
        swapped = Action(Kind.PICK, wrong.side, hero)
        if wrong.kind is Kind.PICK and swapped in self.actions:
            actions[self.actions.index(swapped)] = wrong
        elif wrong.kind is Kind.PICK:
            ban = Action(Kind.FINAL_BAN, wrong.side.other, wrong.hero)
            actions = [replace(a, hero=hero) if a == ban else a for a in actions]
        return self._changed(actions)

    def remove(self, place: int) -> "Draft":
        """Take out one step that never happened, for example a pre-ban.

        Without a pick, the picks after it were entered one place too late. Where the
        order is a confirmed rule they are dealt to the sides again, and final bans have
        to be entered again, because a pick is missing now.
        """
        if not 0 <= place < len(self.actions):
            raise DraftError("There is no such step")
        left = [a for n, a in enumerate(self.actions) if n != place]
        if self.actions[place].kind is Kind.PICK and self.rules["pick_order"].enforced:
            sides = iter([self._owner(who) for who in self.rules.order])
            left = [replace(a, side=next(sides)) if a.kind is Kind.PICK else a
                    for a in left if a.kind is not Kind.FINAL_BAN]
        return self._changed(left)

    def _changed(self, actions: list[Action]) -> "Draft":
        changed = replace(self, actions=tuple(actions), undone=())
        blocked = [p for _, p in changed.problems() if p.severity is Severity.BLOCKED]
        if blocked:
            raise IllegalAction(blocked)
        return changed

    def swap_first(self) -> "Draft":
        """The other side picks first after all.

        Picks and final bans made so far change sides with it, because they were
        entered in turn. Pre-bans stay: they do not depend on who is first.
        """
        def swap(actions: tuple[Action, ...]) -> tuple[Action, ...]:
            return tuple(a if a.kind is Kind.PRE_BAN else replace(a, side=a.side.other)
                         for a in actions)
        return replace(self, first=self.first.other, actions=swap(self.actions),
                       undone=swap(self.undone))

    # Saving

    def to_dict(self) -> dict:
        return {
            "schema_version": SCHEMA_VERSION, "rules": self.rules.version,
            "first": self.first.value, "league": self.league,
            "actions": [[a.kind.value, a.side.value, a.hero] for a in self.actions],
        } | ({"warfare": self.warfare.to_dict()} if self.warfare else {}) | (
            {"match": self.match.value} if self.match is not Match.RANKED else {}) | (
            {"mock": self.mock.to_dict()} if self.mock else {})

    @classmethod
    def read(cls, text: str, known: dict[str, RuleSet]) -> "Draft":
        """The same from the stored text, however damaged that is."""
        try:
            raw = json.loads(text)
        except (ValueError, TypeError, RecursionError) as error:
            raise DraftError("The saved draft is damaged") from error
        return cls.from_dict(raw, known)

    @classmethod
    def from_dict(cls, raw: object, known: dict[str, RuleSet]) -> "Draft":
        """A saved draft, with the rules it was made under.

        It is a record of what happened, so a step against a rule that was confirmed
        only later stays readable. Only what makes no sense is refused.

        The format has stayed 1 with the Warfare Rule and the kind of match: a draft that
        names neither was not asked and is ranked, and versions before 0.11 pass over both,
        and over the round of a Mock Battle.
        """
        try:
            if raw["schema_version"] != SCHEMA_VERSION:  # type: ignore[index]
                raise DraftError("This draft was saved by another version of the app")
            if raw["rules"] not in known:  # type: ignore[index]
                raise DraftError("This draft uses rules the app does not have")
            draft = cls(known[raw["rules"]], Side(raw["first"]), raw["league"])  # type: ignore[index]
            rule = Shown.read(raw.get("warfare"))  # type: ignore[attr-defined]
            match = Match.read(raw.get("match"))  # type: ignore[attr-defined]
            draft = replace(draft, warfare=rule, match=match)
            mock = Round.read(raw.get("mock"))  # type: ignore[attr-defined]
            if match is Match.MOCK and mock:
                draft = replace(draft, mock=mock, rules=mock.rules(draft.rules))
            for kind, side, hero in raw["actions"]:  # type: ignore[index]
                if not isinstance(hero, str):
                    raise DraftError("The saved draft is damaged")
                action = Action(Kind(kind), Side(side), hero)
                if any(p.severity is Severity.BLOCKED and p.rule is None
                       for p in draft.check(action)):
                    raise DraftError("The saved draft is damaged")
                draft = replace(draft, actions=(*draft.actions, action))
        except DraftError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise DraftError("The saved draft is damaged") from error
        return draft
