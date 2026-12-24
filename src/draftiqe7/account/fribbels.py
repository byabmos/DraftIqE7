"""Reader for the save file of the Fribbels Epic 7 Optimizer.

Written strictly to that program's public source code; docs/account_import.md lists every
place. Three things found there decide how the file may be used:

- It carries no version and no format number, so a newer file can only be noticed by what
  it holds. Whatever this reader does not know is reported.
- Heroes are those entered in that program, by the player or its importer. It does not
  prove that each is owned.
- Its final hero stats are calculated: with every awakening, and by default as if level 85
  gear were already reforged. They are not what the game shows.
"""

import re
from collections import Counter
from dataclasses import replace

from draftiqe7.account.model import (
    MAX_SPEED,
    Account,
    AccountHero,
    GearPiece,
    ImportRefused,
    Kind,
    Remarks,
    SavedBuild,
    Slot,
    Stat,
    Substat,
)

# Versions of the program whose real, current files passed. Name one only after that test;
# the app and its guide then claim exactly these (ROADMAP.md, M15).
# 2026-12-24: a real, current file of the owner; every value compared with the file.
TESTED_VERSIONS: tuple[str, ...] = ("1.12.11-offline (RexQian's version)",)

MAX_HEROES = 3000  # sanity limits, not the size of anyone's account
MAX_GEAR = 20_000
MAX_SAVED_BUILDS = 20_000
MAX_NAME = 200
MAX_LEVEL, MAX_ENHANCE, MAX_VALUE, MAX_ROLLS = 100, 15, 100_000, 20
MAX_ARTIFACT_LEVEL = 30
# More than this many entries, and this share of them, not understood: the format changed.
FEW, SHARE = 5, 0.2

SLOTS = {slot.value.title(): slot for slot in Slot}
STATS = {
    "Attack": Stat.ATTACK, "AttackPercent": Stat.ATTACK_PERCENT,
    "Health": Stat.HEALTH, "HealthPercent": Stat.HEALTH_PERCENT,
    "Defense": Stat.DEFENSE, "DefensePercent": Stat.DEFENSE_PERCENT,
    "Speed": Stat.SPEED, "CriticalHitChancePercent": Stat.CRITICAL_CHANCE,
    "CriticalHitDamagePercent": Stat.CRITICAL_DAMAGE,
    "EffectivenessPercent": Stat.EFFECTIVENESS,
    "EffectResistancePercent": Stat.EFFECT_RESISTANCE,
}
RARITIES = {word: word.lower() for word in ("Normal", "Good", "Rare", "Heroic", "Epic")}
SETS = {f"{word}Set": word.lower() for word in (
    "Health", "Defense", "Attack", "Speed", "Critical", "Hit", "Destruction", "Lifesteal",
    "Counter", "Resist", "Unity", "Rage", "Immunity", "Penetration", "Revenge", "Injury",
    "Protection", "Torrent", "Reversal", "Riposte", "Warfare", "Pursuit", "Weakening",
    "Fervor")}

# Every field the program writes. Others are reported, because they mean another version.
_FILE_FIELDS = frozenset({"heroes", "items"})
_ITEM_FIELDS = frozenset(
    "gear rank set enhance level main substats op storage mod name augmentedStats reforgedStats "
    "material mconfidence id modId ingameId ingameEquippedId equippedById equippedByName "
    "heroName locked disableMods reforgeable upgradeable convertable alreadyEquipped priority "
    "wss reforgedWss dpsWss supportWss combatWss duplicateId allowedMods tempStatAccArr".split())
_STAT_FIELDS = frozenset("type value rolls ingameRolls modified".split())
_HERO_FIELDS = frozenset(
    "atk hp def cr cd eff res dac spd ehp hpps ehpps dmg dmgps mcdmg mcdmgps dmgh dmgd s1 s2 s3 "
    "upgrades score bs priority conversions id name index rarity stars attribute role bonusAtk "
    "bonusDef bonusHp bonusAtkPercent bonusDefPercent bonusHpPercent bonusSpeed bonusCr bonusCd "
    "bonusEff bonusRes aeiAtk aeiDef aeiHp aeiAtkPercent aeiDefPercent aeiHpPercent aeiSpeed "
    "aeiCr aeiCd aeiEff aeiRes finalAtkMultiplier finalDefMultiplier finalHpMultiplier "
    "artifactAttack artifactHealth artifactDefense artifactName artifactLevel imprintNumber "
    "eeNumber bonusMaxAtkPercent bonusMaxDefPercent bonusMaxHpPercent modGrade keepStatOptions "
    "rollQuality limitRolls keepStats ignoreStats discardStats sets cp equipment builds "
    "optimizationRequest skillOptions damageMultipliers skills".split())

_FIELD_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,39}")
_TERM = re.compile(r"[A-Z][A-Za-z]{1,39}")
_AMOUNT = re.compile(r"[0-9]{1,5}(\.[0-9]{1,3})?")
_GAME_NUMBER = re.compile(r"[1-9][0-9]*")


class _Unreadable(ValueError):
    """One entry cannot be used. The text says why and holds nothing from the file."""


def _word(value: object, shape: re.Pattern = _TERM) -> str:
    """A technical term from the file, or a stand-in if it does not look like one."""
    return value if isinstance(value, str) and shape.fullmatch(value) else "(not a plain word)"


def _name(value: object) -> str | None:
    """A name that can be stored and shown, or None."""
    if not isinstance(value, str):
        return None
    name = value.strip()
    return name if 0 < len(name) <= MAX_NAME and name.isprintable() else None


def _whole(value: object, most: int) -> int | None:
    return value if type(value) is int and 0 <= value <= most else None


def _choice(value: object) -> object:
    """A field filled from a list of texts whose first entry is "None"."""
    return None if value is None or value == "None" or value == "" else value


class _File:
    """One file on its way into an Account."""

    def __init__(self, data: dict) -> None:
        self.data = data
        self.remarks = Remarks()
        self.pieces: list[GearPiece] = []
        self.gear_places: dict[str, int] = {}  # by the program's own ID of a piece
        self.wearers: dict[int, object] = {}  # the hero ID a piece names, by place
        self.noted_in_game: set[int] = set()

    def new_fields(self, found: dict, known: frozenset[str], where: str) -> None:
        extra = [_word(name, _FIELD_NAME) for name in found if name not in known]
        if extra:
            self.remarks.add(Kind.UNKNOWN, f"{where} with details this app does not know",
                             words=extra)

    # Gear

    def _known(self, value: object, terms: dict, what: str):
        if isinstance(value, str) and value in terms:
            return terms[value]
        # The program leaves out what it did not understand itself.
        words = () if value is None else (_word(value),)
        self.remarks.add(Kind.UNKNOWN, f"pieces of gear with an unknown {what}", words=words)
        return None

    def _substats(self, raw: object) -> tuple[Substat, ...]:
        if not isinstance(raw, list) or len(raw) > 4:
            raise _Unreadable("whose substats cannot be read")
        found = []
        for entry in raw:
            if not isinstance(entry, dict):
                raise _Unreadable("whose substats cannot be read")
            value = _whole(entry.get("value"), MAX_VALUE)
            if value is None:
                raise _Unreadable("with a substat value that is not a plausible number")
            self.new_fields(entry, _STAT_FIELDS, "stats")
            found.append(Substat(self._known(entry.get("type"), STATS, "stat"), value,
                                 self._number(entry, "rolls", MAX_ROLLS, "numbers of rolls"),
                                 entry.get("modified") is True))
        kinds = [substat.stat for substat in found if substat.stat]
        if len(set(kinds)) != len(kinds):
            raise _Unreadable("that name one substat twice")
        return tuple(found)

    def _piece(self, raw: object) -> GearPiece:
        if not isinstance(raw, dict):
            raise _Unreadable("that are not gear")
        slot = SLOTS.get(raw["gear"]) if isinstance(raw.get("gear"), str) else None
        if slot is None:
            raise _Unreadable("for an unknown slot")
        main = raw.get("main")
        if not isinstance(main, dict):
            raise _Unreadable("without a main stat")
        enhance = _whole(raw.get("enhance"), MAX_ENHANCE)
        if enhance is None:
            raise _Unreadable("with an enhancement that is not from 0 to 15")
        value = _whole(main.get("value", 0), MAX_VALUE)
        if value is None:
            raise _Unreadable("with a main stat value that is not a plausible number")
        identity = raw.get("id")
        if isinstance(identity, str) and identity in self.gear_places:
            raise _Unreadable("that are in the file twice")
        substats = self._substats(raw.get("substats"))
        self.new_fields(raw, _ITEM_FIELDS, "pieces of gear")
        self.new_fields(main, _STAT_FIELDS, "stats")
        level = _whole(raw.get("level"), MAX_LEVEL) or None  # it writes 0 for unknown
        if level is None:
            self.remarks.add(Kind.MISSING, "pieces of gear without a level")
        if not value:
            self.remarks.add(Kind.MISSING, "pieces of gear without a main stat value")
        locked = raw.get("locked")
        if type(locked) is not bool:
            self.remarks.add(Kind.MISSING, "pieces of gear without a note on whether they are "
                             "locked")
        place = len(self.pieces) + 1
        if isinstance(identity, str):
            self.gear_places[identity] = place
        self.wearers[place] = raw.get("equippedById")
        if _GAME_NUMBER.fullmatch(str(raw.get("ingameEquippedId", ""))):
            self.noted_in_game.add(place)
        return GearPiece(
            place, slot, self._known(raw.get("set"), SETS, "set"),
            self._known(raw.get("rank"), RARITIES, "rarity"), level, enhance,
            self._known(main.get("type"), STATS, "stat"), value or None, substats,
            locked if type(locked) is bool else None)

    def _number(self, raw: dict, field: str, most: int, what: str) -> int | None:
        """A whole number that may be missing, but must make sense if it is there."""
        value = _whole(raw.get(field), most)
        if value is None and raw.get(field) is not None:
            self.remarks.add(Kind.LEFT_OUT, f"{what} that are not from 0 to {most}")
        return value

    # Heroes

    def _amount(self, raw: dict, field: str, what: str) -> str | None:
        value = _choice(raw.get(field))
        if value is None:
            return None
        if isinstance(value, str) and _AMOUNT.fullmatch(value):
            return value
        self.remarks.add(Kind.LEFT_OUT, f"{what} that are not a number")
        return None

    def _saved_builds(self, raw: object) -> tuple[SavedBuild, ...]:
        found = []
        for entry in raw if isinstance(raw, list) else ():
            items = entry.get("items") if isinstance(entry, dict) else None
            places = [self.gear_places.get(item) if isinstance(item, str) else None
                      for item in items] if isinstance(items, list) else [None]
            if None in places or len(set(places)) != 6 or len(
                    {self.pieces[place - 1].slot for place in places}) != 6:
                self.remarks.add(Kind.LEFT_OUT, "saved builds that do not name six known pieces")
                continue
            mods = entry.get("mods")
            found.append(SavedBuild(
                _name(entry.get("name")), tuple(places),
                isinstance(mods, list) and any(mod is not None for mod in mods)))
        return tuple(found)

    def _hero(self, raw: object, place: int) -> AccountHero:
        if not isinstance(raw, dict):
            raise _Unreadable("that are not heroes")
        name = _name(raw.get("name"))
        if name is None:
            raise _Unreadable("without a usable name")
        self.new_fields(raw, _HERO_FIELDS, "heroes")
        artifact = _choice(raw.get("artifactName"))
        if artifact is not None:
            artifact = _name(artifact)
            if artifact is None:
                self.remarks.add(Kind.LEFT_OUT, "artifacts without a usable name")
        level = _choice(raw.get("artifactLevel")) if artifact else None
        if level is not None and not (
                isinstance(level, str) and re.fullmatch(r"[0-9]{1,2}", level)
                and int(level) <= MAX_ARTIFACT_LEVEL):
            self.remarks.add(Kind.LEFT_OUT, "artifact levels that are not from 0 to 30")
            level = None
        # The program writes 0 for what it does not know, such as the speed of a hero who
        # does not wear six pieces.
        stars = self._number(raw, "stars", 6, "numbers of stars")
        speed = self._number(raw, "spd", MAX_SPEED, "speeds")
        return AccountHero(
            place, name, stars or None, speed or None,
            artifact, None if level is None else int(level),
            self._amount(raw, "imprintNumber", "imprints"),
            self._amount(raw, "eeNumber", "exclusive equipment values"),
            self._saved_builds(raw.get("builds")))

    def _wear(self, heroes: list[tuple[AccountHero, dict]]) -> None:
        """Say who wears what, but only where hero and piece agree.

        The file states it twice: a piece names its hero, and a hero lists the pieces.
        """
        claims: dict[int, list[int]] = {}
        for hero, raw in heroes:
            equipment = raw.get("equipment")
            if not isinstance(equipment, dict):
                self.remarks.add(Kind.MISSING, "heroes whose worn gear cannot be read",
                                 hero=hero.name)
                continue
            for slot, item in equipment.items():
                identity = item.get("id") if isinstance(item, dict) else None
                place = self.gear_places.get(identity) if isinstance(identity, str) else None
                if place is None:
                    self.remarks.add(Kind.CONFLICT, "worn pieces that are not among the gear read",
                                     hero=hero.name)
                elif SLOTS.get(slot) is not self.pieces[place - 1].slot:
                    self.remarks.add(Kind.CONFLICT, "pieces worn in the wrong slot",
                                     hero=hero.name)
                else:
                    claims.setdefault(place, []).append(hero.place)
        identities = {hero.place: raw.get("id") for hero, raw in heroes}
        for index, piece in enumerate(self.pieces):
            wearer, claimed = self.wearers[piece.place], claims.get(piece.place, [])
            if len(claimed) == 1 and wearer is not None and identities[claimed[0]] == wearer:
                self.pieces[index] = replace(piece, worn_by=claimed[0])
            elif claimed or wearer is not None:
                self.remarks.add(Kind.CONFLICT, "pieces where the file disagrees with itself about "
                                 "who wears them; they are kept as not worn")
            elif piece.place in self.noted_in_game:
                self.remarks.add(Kind.MISSING, "pieces that someone wears in the game, but not in "
                                 "this file")

    def account(self) -> Account:
        self.new_fields(self.data, _FILE_FIELDS, "parts of the file")
        raw_gear, raw_heroes = self.data["items"], self.data["heroes"]
        for raw in raw_gear:
            try:
                self.pieces.append(self._piece(raw))
            except _Unreadable as problem:
                self.remarks.add(Kind.LEFT_OUT, f"pieces of gear {problem}")
        heroes: list[tuple[AccountHero, dict]] = []
        for raw in raw_heroes:
            try:
                heroes.append((self._hero(raw, len(heroes) + 1), raw))
            except _Unreadable as problem:
                self.remarks.add(Kind.LEFT_OUT, f"heroes {problem}")
        _refuse_if_mostly_unread(len(self.pieces), len(raw_gear), "pieces of gear")
        _refuse_if_mostly_unread(len(heroes), len(raw_heroes), "heroes")
        self._wear(heroes)
        repeated = Counter(hero.name for hero, _ in heroes)
        for name, times in repeated.items():
            if times > 1:
                self.remarks.add(Kind.CONFLICT, "heroes who are in the file more than once",
                                 hero=name)
        return Account(FRIBBELS.id, tuple(hero for hero, _ in heroes), tuple(self.pieces),
                       self.remarks.all())


def _refuse_if_mostly_unread(read: int, total: int, what: str) -> None:
    bad = total - read
    if total and (not read or (bad > FEW and bad > SHARE * total)):
        raise ImportRefused(
            f"{bad} of {total} {what} in this file cannot be understood. It is damaged, or from a "
            "version of the program that saves differently. Nothing was imported.")


class FribbelsReader:
    id = "fribbels"
    name = "Fribbels Epic 7 Optimizer"
    usual_place = r"Documents\FribbelsOptimizerSaves\autosave.json"
    file_types = "*.json"
    # Facts a player may expect that no Fribbels file has.
    never_in_file = (
        "how ready a hero is", "awakening and skill enhancements", "the kind of an imprint",
        "locks set in the game", "heroes that were never entered in the optimizer",
        "gear its importer left out, by default everything below +6",
    )

    @property
    def tested_versions(self) -> tuple[str, ...]:
        return TESTED_VERSIONS

    def recognises(self, data: dict) -> bool:
        return "heroes" in data and "items" in data

    def read(self, data: dict) -> Account:
        heroes, items = data["heroes"], data["items"]
        if not isinstance(heroes, list) or not isinstance(items, list):
            raise ImportRefused("The lists of heroes and gear cannot be read. The file is damaged, "
                                "or from a version of the program that saves differently.")
        if not heroes and not items:
            raise ImportRefused("This save is empty: it holds no heroes and no gear. Load your "
                                "account in the optimizer first.")
        if len(heroes) > MAX_HEROES or len(items) > MAX_GEAR or sum(
                len(hero["builds"]) for hero in heroes
                if isinstance(hero, dict) and isinstance(hero.get("builds"), list)
                ) > MAX_SAVED_BUILDS:
            raise ImportRefused("The file holds more heroes, gear or builds than any account can.")
        # What the program's importer writes to gear.txt has the same two lists, but it is
        # not a save: nobody wears anything in it.
        if any(isinstance(item, dict) and "augmentedStats" not in item for item in items) and (
                not any(isinstance(hero, dict) and "equipment" in hero for hero in heroes)):
            raise ImportRefused("This looks like gear.txt, which the optimizer's importer writes. "
                                "Merge it in the optimizer, then choose autosave.json.")
        return _File(data).account()


FRIBBELS = FribbelsReader()
