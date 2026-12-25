"""The Battle Rules of a Mock Battle: what a room is set to, and what follows for each round.

The app cannot see the room, so the player sets the same here. A round is an ordinary draft
under the ordinary rules engine: `Round.rules` gives it the ranked rules with what is
different in this room, and nothing else decides what is allowed. docs/mock_battle.md names
the source of every rule, and what no source says. Whatever is not certain is an option with
a `check`, and a step against it is marked, never refused.
"""

from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum

from draftiqe7.draft.rules import FIRST, SECOND, Evidence, Rule, RuleSet, Trust

MAX_NAME = 40


class BattleRules(StrEnum):
    """By the names the game uses."""

    STANDARD = "standard"
    ROUND_MODE = "round_mode"
    LUNATIC_DRAFT = "lunatic_draft"
    DRAFT_MODE = "draft_mode"
    NO_DUPLICATE_CLASSES = "no_duplicate_classes"

    @classmethod
    def _missing_(cls, _value: object) -> None:
        return None


NAMES = {
    BattleRules.STANDARD: "Standard",
    BattleRules.ROUND_MODE: "Round Mode",
    BattleRules.LUNATIC_DRAFT: "Lunatic Draft",
    BattleRules.DRAFT_MODE: "Draft Mode",
    BattleRules.NO_DUPLICATE_CLASSES: "No Duplicate Classes",
}
LINES = {
    BattleRules.STANDARD: "One draft as in a Rank Battle.",
    BattleRules.ROUND_MODE: "Several rounds. Every Pre-ban stays for the rounds after it.",
    BattleRules.LUNATIC_DRAFT: "Several rounds. The ten heroes picked in a round are banned "
                               "for both in the next one. Pre-bans stay.",
    BattleRules.DRAFT_MODE: "Five times one of three random heroes. The game gives the gear.",
    BattleRules.NO_DUPLICATE_CLASSES: "Five heroes of five different classes.",
}
IN_ROUNDS = (BattleRules.ROUND_MODE, BattleRules.LUNATIC_DRAFT)

_SEEN = date(2026, 12, 25)
_HELP = Evidence("In-game help, copied by gacha.gg", "https://www.gacha.gg/epic-seven/modes",
                 _SEEN, official=True)
_SOURCES = {
    BattleRules.ROUND_MODE: Evidence(
        "Update notice, copied by Epic7x",
        "https://epic7x.com/3-02-update-specialty-change-adin-glenn-tywin-banner-and-new-chapter/",
        _SEEN, official=True, published=date(2022, 3, 2)),
    BattleRules.LUNATIC_DRAFT: Evidence(
        "Update notice, copied by Epic7DB", "https://epic7db.com/news/424-thu-update-content",
        _SEEN, official=True, published=date(2025, 4, 23)),
}


@dataclass(frozen=True)
class Room:
    """The options of a room, as the player has set them."""

    battle_rules: BattleRules = BattleRules.STANDARD
    best_of: int = 1  # 1 is Single Round
    pre_bans: int = 2  # of each player in Round 1
    added: int = 0  # of each player in every later round
    ban_protection: bool = True
    warfare: bool = False
    friend: str = ""  # on this PC only

    @property
    def name(self) -> str:
        return NAMES[self.battle_rules]

    @property
    def needed(self) -> int:
        """Rounds to win."""
        return self.best_of // 2 + 1

    @property
    def opponent(self) -> str:
        return self.friend or "Opponent"

    def with_rules(self, battle_rules: BattleRules) -> "Room":
        """Other Battle Rules with their usual options. What is no part of them stays."""
        return replace(USUAL[battle_rules], warfare=self.warfare, friend=self.friend)

    def to_dict(self) -> dict:
        return {"battle_rules": self.battle_rules.value, "best_of": self.best_of,
                "pre_bans": self.pre_bans, "added": self.added,
                "ban_protection": self.ban_protection, "warfare": self.warfare,
                "friend": self.friend}

    @classmethod
    def read(cls, raw: object) -> "Room | None":
        """None without known Battle Rules. Any other option that is damaged is the usual."""
        if not isinstance(raw, dict) or raw.get("battle_rules") not in tuple(BattleRules):
            return None
        room = USUAL[BattleRules(raw["battle_rules"])]
        for option in options(room.battle_rules):
            value = raw.get(option.field)
            if any(type(value) is type(given) and value == given for given, _ in option.values):
                room = replace(room, **{option.field: value})
        friend = raw.get("friend")
        return replace(room, friend=friend.strip()[:MAX_NAME] if isinstance(friend, str) else "")


# As the sources have them, or as they are inferred: see options().
USUAL = {
    BattleRules.STANDARD: Room(),
    BattleRules.ROUND_MODE: Room(BattleRules.ROUND_MODE, best_of=3, added=1),
    BattleRules.LUNATIC_DRAFT: Room(BattleRules.LUNATIC_DRAFT, best_of=3, added=2),
    BattleRules.DRAFT_MODE: Room(BattleRules.DRAFT_MODE, pre_bans=0, ban_protection=False),
    BattleRules.NO_DUPLICATE_CLASSES: Room(BattleRules.NO_DUPLICATE_CLASSES, pre_bans=0),
}


@dataclass(frozen=True)
class Option:
    """One option of a room, with what can be chosen."""

    field: str  # of Room
    title: str
    values: tuple[tuple[int | bool, str], ...]
    check: str = ""  # why to look in the room; empty if a source says it


_SWITCH = ((True, "On"), (False, "Off"))
_NUMBERS = tuple((n, str(n)) for n in range(3))
_ROUNDS = ((1, "Single Round"), (3, "Best of 3"), (5, "Best of 5"), (7, "Best of 7"))


def options(battle_rules: BattleRules) -> tuple[Option, ...]:
    """What can be set for these Battle Rules, and which of it no source settles."""
    R = BattleRules
    pre_bans = "Pre-bans of each player" + (", Round 1" if battle_rules in IN_ROUNDS else "")
    protection = Option("ban_protection", "Ban Protection for the third slot", _SWITCH, (
        "The in-game help says that Draft Arena has none." if battle_rules is R.DRAFT_MODE else
        "The in-game help does not name it for these Battle Rules."))
    warfare = Option("warfare", "Warfare Rules", _SWITCH)
    if battle_rules is R.DRAFT_MODE:
        return protection, warfare
    if battle_rules is R.STANDARD:
        return Option("pre_bans", pre_bans, _NUMBERS,
                      "Taken from Rank Battles."), protection, warfare
    if battle_rules is R.NO_DUPLICATE_CLASSES:
        return Option("pre_bans", pre_bans, _NUMBERS,
                      "The in-game help names none."), protection, warfare
    rounds = Option("best_of", "Rounds", _ROUNDS)
    if battle_rules is R.ROUND_MODE:
        return rounds, Option("pre_bans", pre_bans, _NUMBERS), protection, warfare
    return (rounds,
            Option("pre_bans", pre_bans, _NUMBERS, "No source names the choices."),
            Option("added", "Pre-bans of each player, later rounds", _NUMBERS,
                   "The in-game help says as in Round Mode, which is 1, but also up to 38 "
                   "banned heroes, which takes 2."),
            protection, warfare)


@dataclass(frozen=True)
class Played:
    """A round that is over."""

    won: bool | None  # None: the player has not said
    pre_bans: tuple[str, ...] = ()
    picks: tuple[str, ...] = ()  # of both teams, also those banned at the end

    def to_dict(self) -> dict:
        return {"won": self.won, "pre_bans": list(self.pre_bans), "picks": list(self.picks)}

    @classmethod
    def read(cls, raw: object) -> "Played":
        heroes = [tuple(raw[key]) for key in ("pre_bans", "picks")]  # type: ignore[index]
        won = raw["won"]  # type: ignore[index]
        if not all(isinstance(hero, str) for some in heroes for hero in some) or (
                won is not None and type(won) is not bool):
            raise ValueError("A round that was played is damaged")
        return cls(won, *heroes)


@dataclass(frozen=True)
class Round:
    """One round of a Mock Battle. It is stored with its draft and holds all it depends on,
    so that a draft keeps its rules whatever becomes of the drafts before it."""

    match: str  # the same for every round of one Mock Battle
    room: Room
    before: tuple[Played, ...] = ()

    @property
    def number(self) -> int:
        return len(self.before) + 1

    @property
    def score(self) -> tuple[int, int]:
        """Rounds won by the player and by the opponent."""
        won = [played.won for played in self.before]
        return won.count(True), won.count(False)

    @property
    def over(self) -> bool:
        return max(self.score) >= self.room.needed

    @property
    def another_may_follow(self) -> bool:
        """Whether a round may come after this one, for which something is worth keeping."""
        return min(self.score) + 1 < self.room.needed

    @property
    def spends_picks(self) -> bool:
        """Lunatic Draft: whoever is picked now is banned in the next round, if there is one."""
        return self.room.battle_rules is BattleRules.LUNATIC_DRAFT and self.another_may_follow

    @property
    def i_choose_first(self) -> bool | None:
        """Round Mode: the loser of the round before chooses who picks first. None: the room
        or the game says it, and the app does not know."""
        if self.room.battle_rules is not BattleRules.ROUND_MODE or not self.before or (
                self.before[-1].won is None):
            return None
        return not self.before[-1].won

    # Who is gone

    @property
    def earlier_pre_bans(self) -> dict[str, str]:
        """Heroes pre-banned in an earlier round, and in which one: gone for the whole match."""
        found: dict[str, str] = {}
        if self.room.battle_rules in IN_ROUNDS:
            for number, played in enumerate(self.before, 1):
                for hero in played.pre_bans:  # one both had pre-banned counts once
                    found.setdefault(hero, f"Pre-banned in Round {number}")
        return found

    @property
    def lunatic_ban_list(self) -> dict[str, str]:
        """Heroes picked in the round before, with the reason: gone in this one only."""
        if self.room.battle_rules is not BattleRules.LUNATIC_DRAFT or not self.before:
            return {}
        return dict.fromkeys(self.before[-1].picks, "Lunatic Ban list")

    # The rules of this round

    @property
    def pre_bans(self) -> int:
        """Of each player in this round."""
        return self.room.pre_bans if self.number == 1 else self.room.added

    def rules(self, ranked: RuleSet) -> RuleSet:
        """The ranked rules with what is different here. The version stays theirs."""
        room, own = self.room, self.room.battle_rules
        sources = (_HELP, *([_SOURCES[own]] if own in _SOURCES else []))
        doubtful = {option.field for option in options(own) if option.check}

        def rule(name: str, value: object, field: str = "") -> Rule:
            return Rule(name, value,
                        Trust.UNCERTAIN if field in doubtful else Trust.OFFICIAL, sources)

        def unknown(name: str, value: object = None) -> Rule:
            return Rule(name, value, Trust.UNKNOWN, sources)

        count = "pre_bans" if self.number == 1 else "added"
        changed = [rule(name, self.pre_bans, count)
                   for name in ("pre_bans_champion_up", "pre_bans_below_champion")]
        changed.append(rule(
            "protected_picks", ranked["protected_picks"].value if room.ban_protection else [],
            "ban_protection"))
        if own is BattleRules.DRAFT_MODE:  # both choose at the same time, each from three
            size = ranked.team_size
            changed += [unknown("pick_order", [[FIRST, size], [SECOND, size]]),
                        unknown("same_hero_both_sides")]
        elif own is BattleRules.NO_DUPLICATE_CLASSES:
            changed += [rule("different_classes", True),
                        # No source describes them for these Battle Rules.
                        replace(ranked["pick_order"], trust=Trust.UNCERTAIN),
                        replace(ranked["same_hero_both_sides"], trust=Trust.UNCERTAIN)]
        if own in IN_ROUNDS:
            changed.append(rule("earlier_pre_bans", self.earlier_pre_bans))
        if own is BattleRules.LUNATIC_DRAFT:
            changed.append(rule("lunatic_ban_list", self.lunatic_ban_list))
        return replace(ranked, rules={**ranked.rules, **{one.name: one for one in changed}})

    # Storing it

    def to_dict(self) -> dict:
        return {"match": self.match, "room": self.room.to_dict(),
                "before": [played.to_dict() for played in self.before]}

    @classmethod
    def read(cls, raw: object) -> "Round | None":
        """None for anything unusable: the rest of the draft counts more than this."""
        try:
            match, room = raw["match"], Room.read(raw["room"])  # type: ignore[index]
            before = tuple(Played.read(played) for played in raw["before"])  # type: ignore[index]
        except (KeyError, TypeError, ValueError):
            return None
        if room is None or not isinstance(match, str) or not match:
            return None
        return cls(match, room, before)
