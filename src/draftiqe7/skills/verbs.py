"""What the verbs of a skill text mean, one method for each. `sentence` puts them together."""

import re
from dataclasses import replace

from draftiqe7.skills.conditions import STARTS
from draftiqe7.skills.cursor import MEANT, Context, Cursor, Draft, NotRead, Person
from draftiqe7.skills.model import ALL, UNKNOWN_CHANCE, What, Who
from draftiqe7.skills.words import (
    BUFF_NAMES,
    DEBUFF_NAMES,
    DEBUFFS,
    MEASURES,
    RESOURCE_NAMES,
    RESOURCES,
    STAT_NAMES,
)

_WEAKER = re.compile(  # against whom Effect Resistance is ignored
    r"of (?:any )?targets with (?:less max health than the caster|(max health|speed|attack) lower "
    r"than the caster's \1)")
_STACKED = re.compile(r"when (?:the target's )?([a-z ]+?) is (?:stacked to )?\d+")
AS_DEBUFF = {verb: DEBUFFS[verb] for verb in (
    "stun", "silence", "provoke", "burn", "poison", "seal", "restrict", "immobilize", "detain",
    "target", "curse", "freeze", "bind", "beguile", "bleed", "bomb")}
# With one of these words it is no name of an effect, but something the reader does not know.
_NO_NAME = frozenset({
    "damage", "lethal", "same", "their", "effects", "effect", "health", "chance", "instead",
    "buffs", "debuffs", "cooldown", "readiness", "turn", "attack", "maximum", "number",
    "immunity", "resistance", "defense", "speed", "one", "which", "all", "each", "any"})
_NOT_MOVING = "not those which prevent movement"
_NOUNS = frozenset({"bleeding", "burning", "poisoning", "silence", "provoke", "restrict", "seal",
                    "bind", "burn", "poison", "curse", "bleed", "bomb", "stun", "target",
                    "revive", "counterattack", "reflect"})  # verbs in form, but names of effects as well


class Verbs(Cursor):
    """The verb itself is read already when its method is called."""

    def __init__(self, text: str, about: Context) -> None:
        super().__init__(text, about)
        self.chance: int | None = None
        self.fresh = False  # the chance was named right before this verb
        self.bare = False
        self.last: list[Draft] = []
        self.up: bool | None = None  # whether the last change went up

    def _chance(self, look: bool = False) -> bool:
        start = self.i
        self.take("with", "has", "have", "of")
        self.take("a", "an")
        value = self.percent()
        if value is not None and self.take("chance each of", "chance each to", "chance of",
                                           "chance to", "chance", "each to", "to"):
            if look:
                self.i = start
                return True
            self.chance, self.fresh = value, True
            self.take("be", "being")
            return True
        if value is None and self.words[self.i - 1:self.i] == ["a"] and self.take(
                "chance to"):  # the text gives no number
            if look:
                self.i = start
                return True
            self.chance, self.fresh = UNKNOWN_CHANCE, True
            return True
        self.i = start
        return False

    def add(self, what: What, **more) -> Draft:
        one = Draft(what, group=self.group, chance=self.chance, whens=self.whens, if_=self.state,
                    foe=self.here, before=self.foe, bare=self.bare, **more)
        self.drafts.append(one)
        return one

    def mentioned(self, end: int) -> Person | None:
        """Whoever is named among colour, and past it."""
        found = None
        while self.i < end:
            if person := self.whom():
                found = person
                self.meet(person)
            else:
                self.i += 1
        return found

    # Attacks and damage

    def _do_attack(self) -> None:
        if self.last and self.last[0].hit and self.last[0] is self.drafts[-1]:
            one = self.last[0]  # "pierces through the enemy before attacking" is one attack
        else:
            one = self.add(What.ATTACK, helps=False)
        self.last = [one]
        self._attack_whom(one)

    def _attack_whom(self, one: Draft) -> None:
        one.chance = None  # the attack itself always comes
        self.take("again", "repeatedly", "continuously", "consecutively")
        self.take("against")
        if person := self.whom():
            one.who, one.whom = person
            self.meet(person)
        if self.take("with the same skill as an extra attack"):
            one.thing = "extra attack"
        end = self.colour_end()
        if end > self.i and (person := self.mentioned(end)) and one.who is None:
            one.who, one.whom = person
        if one.who is None or one.who == MEANT:
            one.who, one.whom = self.foe or (Who.ENEMY, "")
        if one.who.friendly:
            raise NotRead("attacks an ally")
        self.foe = self.here = one.who, one.whom
        if self.take("after a"):  # "again after a swordstorm"
            self.i = self.colour_end()
        self.modifiers([one], ())

    def _do_deal(self) -> None:
        self.take("an")
        if self.take("huge damage", "damage"):
            if self.at("proportional to") or self.at("equivalent to"):
                one = self.add(What.GROWS, thing="damage", who=Who.SELF)
                return self.modifiers([one], ())
            one = self.add(What.ATTACK, helps=False)
            self.last = [one]
            self.take("to")
            return self._attack_whom(one)
        self._extra_damage()

    def _extra_damage(self) -> None:
        more = self.take("additional")
        value = self.number()
        kind = self.take("additional fixed damage", "fixed damage", "additional damage", "damage")
        if not kind or kind == "damage" and not more:
            raise NotRead("damage")
        one = self.add(What.EXTRA_DAMAGE, amount=value, helps=False,
                       thing="fixed damage" if "fixed" in kind else "")
        self.last = [one]
        self.modifiers([one], ("on", "to"))

    def _do_penetrate(self) -> None:
        self._penetration(self.whose())

    def _penetration(self, whose: Person | None) -> None:
        one = self.add(What.PENETRATES, helps=False, thing="Defense")
        if whose:
            one.who, one.whom = whose
        if self.take("defense"):
            if self.take("of"):
                if not (people := self.people()):
                    raise NotRead("defense of")
                if people[0][0] == MEANT and self.take(
                        "with the highest defense", "with the highest max health"):
                    people = [(Who.ENEMY_BY_STAT, "the target " + " ".join(
                        self.words[self.i - 4:self.i]))]
                self.reach([one], people)
        elif not (self.at("by") and any(d.what is What.PENETRATES for d in self.drafts[:-1])):
            raise NotRead("defense")
        self.modifiers([one], ())
        self.last, one.own = [one], True
        if self.take(", with an additional", ", and by an additional"):
            more = self.add(What.PENETRATES, helps=False, thing="Defense", who=one.who,
                            amount=self.percent(), percent=True)
            self.modifiers([more], ())
        while self.take(", or", "or"):  # "or by 100% when the enemy is stunned"
            more = self.add(What.PENETRATES, helps=False, thing="Defense", who=one.who)
            self.modifiers([more], ())

    def _do_ignore(self) -> None:
        things = []
        while found := self.take(
                "effect resistance", "damage sharing effects", "damage sharing effect", "damage sharing",
                "damage share",
                "damage reduction effects", "damage reduction", "elemental disadvantage"):
            things.append({"damage share": "damage sharing", "effect resistance":
                           "Effect Resistance"}.get(found, found.removesuffix("s").removesuffix(" effect")))
            if not (self.at("and") and self.word(1) in ("damage", "effect")):
                break
            self.i += 1
        if not things:
            raise NotRead("ignore")
        made = [self.add(What.IGNORES, helps=False, thing=thing) for thing in things]
        rest = _WEAKER.match(" ".join(self.words[self.i:]))
        if state := rest and self.take(rest[0]):
            for one in made:
                one.if_ = ", ".join(filter(None, (one.if_, state)))
        self.modifiers(made, ())

    def _do_absorb(self) -> None:
        self.need("some of the damage dealt as health", "some of the damage as health",
                  "some of the damage to heal all allies")
        one = self.add(What.HEAL, who=Who.SELF, grows="damage dealt")
        if self.words[self.i - 1] == "allies":
            one.who = Who.ALLIES
        self.modifiers([one], ("to",))

    def _do_detonate(self) -> None:
        self.take("any", "all")
        things = []
        while found := self.named_in(DEBUFF_NAMES):
            things.append(found)
            self.take("effects", "effect")
            if not self.take("and"):
                break
        if not things:
            raise NotRead("detonate")
        self.take("effects", "effect")
        self.take("inflicted")
        self.modifiers([self.add(What.DETONATE, helps=False, thing=thing) for thing in things],
                       ("on",))

    # Buffs and debuffs

    def _do_dispel(self) -> None:
        count = self.number()
        self.take("of")
        whose = self.whose()
        self.take("random")
        if name := self.named_in(BUFF_NAMES):  # "dispels stealth from all enemies"
            one = self.add(What.STRIP, helps=False, thing=name)
            return self.modifiers([one], ("from",))
        kind = self.need("buffs", "buff", "debuffs", "debuff")
        good = kind.startswith("debuff")
        prevents = self.take("which prevent movement", "which prevents movement")
        one = self.add(What.CLEANSE if good else What.STRIP, helps=good,
                       times=ALL if count is None else count,
                       thing="debuffs which prevent movement" if prevents else "")
        if whose:
            one.who, one.whom = whose
        self.take("each")
        self.take("inflicted", "granted")
        self.modifiers([one], ("from", "on", "to", "of"))
        if one.who is Who.SELF and not good or isinstance(one.who, Who) and (
                one.who.friendly and not good):
            one.helps = None  # its own buffs, as a price

    def _do_steal(self) -> None:
        one = self.add(What.STEAL, times=self.number(), helps=False)
        self.need("buffs", "buff")
        self.modifiers([one], ("from",))

    def _do_transfer(self) -> None:
        one = self.add(What.TRANSFER, times=self.number(), helps=False)
        self.need("debuffs", "debuff")
        self.take("inflicted on the caster", "from the caster")
        self.modifiers([one], ("to",))

    def _do_grant(self) -> None:
        if self.take("their effects"):  # of the buffs just stolen
            one = self.add(What.BUFF, thing="the stolen buffs", helps=True)
            return self.modifiers([one], ("to",))
        if self.take("the same effects to the caster"):
            made = [replace(one, whens=self.whens, if_=self.state, group=self.group)
                    for one in self.about.drafts if one.what is What.BUFF]
            if not made:
                raise NotRead("the same effects")
            self.drafts += made
            return
        self._grant(self.people())

    def _grant(self, people: list[Person]) -> None:
        things = []
        while True:
            things += self._boon()
            if self.at("( greater )"):
                self._bracket(things)
            if self.at("and") and self.form(1) in ("s", "ing") and self.word(1) not in _NOUNS:
                break
            start = self.i
            if not self.take(", and", "and", ","):
                break
            if not self._boon_ahead():
                self.i = start
                break
        if people:
            self.reach(things, people)
        self.modifiers(things, ("to", "of") if not people else ())
        if self.at("and combat readiness by"):  # "grants vigor and Combat Readiness by 20%"
            self.i += 3
            return self.modifiers([self.add(What.PUSH, helps=True)])
        start = self.i  # "... to all allies and a barrier to ..."
        if self.take(", and", "and") and (
                self.form() in (None, "ed") or self.word() in _NOUNS):
            if self._boon_ahead():
                return self._grant([])
        self.i = start

    def _boon_ahead(self) -> bool:
        """Whether another thing to grant follows, and not another kind of action."""
        start, count, group = self.i, len(self.drafts), self.group
        try:
            self._boon()
            found = self.i >= self.end or self.word() in (
                "to", "for", "and", ",", "(", "once", "when", "before", "of", "proportional")
            person_first = self.words[start] in ("the", "all") and self.words[
                start + 1:start + 2] and self.words[start + 1] in (
                "caster", "caster's", "allies", "enemies", "target")
        except NotRead:
            found = person_first = False
        self.i, self.group = start, group
        del self.drafts[count:]
        return bool(found and not person_first and self.word() not in STARTS)

    def _boon(self) -> list[Draft]:
        """One thing that is granted."""
        start = self.i
        if self.at("immunity to") and self.word(2) in DEBUFF_NAMES:
            self.i += 2
            count = len(self.drafts)
            self._immune()
            return self.drafts[count:]
        self.take("a a", "a", "an", "the")
        if value := self.percent():
            if self.take("damage reduction", "additional damage reduction"):
                return [self.add(What.LESS_DAMAGE, amount=value, percent=True, helps=True)]
            if self.take("damage share from the damage received by the ally in the back row"):
                return [self.add(What.DAMAGE_SHARE, amount=value, percent=True, helps=True,
                                 who=Who.BACK_ALLY)]
            if self.take("damage share from the damage received by the ally",
                         "damage sharing from the damage received by the ally",
                         "damage sharing"):
                return [self.add(What.DAMAGE_SHARE, amount=value, percent=True, helps=True,
                                 who=Who.OTHER_ALLIES)]
            if self.take("resource increase"):
                return [self.add(What.STAT_UP, amount=value, percent=True, helps=True,
                                 thing="every resource gained")]
            raise NotRead("%")
        if self.take("extra turn"):
            return [self.add(What.EXTRA_TURN, helps=True)]
        if self.take("extra attack"):
            self.take("with the same skill")
            return [self.add(What.EXTRA_ATTACK, who=Who.SELF, thing="the same skill")]
        if self.take("barrier"):
            return [self.add(What.BARRIER, helps=True)]
        self.take("stackable")
        if self.take("increased", "increase"):
            stat = self.named_in(STAT_NAMES)
            if not stat:
                raise NotRead("increased")
            return [self.add(What.BUFF, thing="Increased " + stat, helps=True)]
        count = self.number() if self.word().isdigit() or self.word() in ("one", "two") else None
        if stat := self.word() in STAT_NAMES and self._after_increased() and self.named_in(
                STAT_NAMES):  # "increased Attack and Speed"
            return [self.add(What.BUFF, thing="Increased " + stat, helps=True)]
        name = self.named_in(BUFF_NAMES) or self._name(start)
        return [self.add(What.BUFF, thing=name, times=count, helps=True)]

    def _after_increased(self) -> bool:
        return bool(self.drafts) and self.drafts[-1].thing.startswith("Increased ")

    def _name(self, start: int) -> str:
        """An effect that only this hero has: its name as the text writes it."""
        at = self.i
        while self.i < self.end and self.i - at < 4:
            word = self.word()
            if word == "of" and self.word(1) in ("the", "battle", "chiron", "punishment"):
                self.i += 2 if self.word(1) != "the" else 3
                continue
            if word in ("to", "for", "and", ",", "(", "once", "when", "before", "on", "from",
                        "of", "which", "or", "instead") or self.form() == "s" or not (
                            word[0].isalpha() or word in "!-§" or word.startswith("§")):
                break
            if self.i == at and word in ("same", "their", "effects", "a", "maximum"):
                raise NotRead(word)
            self.i += 1
        if self.i == at or self.i > self.end or _NO_NAME.intersection(self.words[at:self.i]):
            self.i = start
            raise NotRead(self.word())
        name = " ".join(self.raw[at:self.i]).replace(" !", "!").replace(" - ", "-")
        return name

    def _do_inflict(self) -> None:
        things = []
        while True:
            things.append(self._bane())
            start = self.i
            if self.at("and") and self.form(1) in ("s", "ing") and self.word(1) not in _NOUNS:
                break
            if not self.take(", and", "and", ","):
                break
            if self.form() not in (None, "ed") and self.word() not in _NOUNS or self._chance(
                    look=True) or self.word() in STARTS:
                self.i = start
                break
            if self.word() == "up":
                continue
            before = len(self.drafts)
            try:
                self._bane()
            except NotRead:
                self.i = start
                break
            finally:
                del self.drafts[before:]
            self.i = start
            self.take(", and", "and", ",")
        self.last = things
        self.modifiers(things, ("on", "to"))
        start = self.i  # "two bleeding effects for 2 turns and decreased Attack for 1 turn"
        if self.take("and") and (self.form() == "ed" or self.form() in (None, "") and (
                self.word() in DEBUFF_NAMES or self.at("a random debuff"))):
            return self._do_inflict()
        self.i = start

    def _bane(self) -> Draft:
        """One thing that is inflicted."""
        start = self.i
        self.take("a", "an")
        if self.take("up to"):
            value = self.percent()
            self.need("injuries")
            return self.add(What.INJURY, most=value, percent=True, helps=False)
        if self.take("injuries"):
            return self.add(What.INJURY, helps=False)
        if self.take("lethal damage"):
            return self.add(What.EXTRA_DAMAGE, thing="lethal damage", helps=False)
        if self.at("damage on the attacker"):
            self.i += 1
            return self.add(What.EXTRA_DAMAGE, helps=False)
        if self.word().isdigit() and self.word(1) not in DEBUFF_NAMES or (
                self.at("additional damage")):
            value = self.number()
            if self.take("soul removal"):
                return self.add(What.TAKE, thing="Soul", amount=value, helps=False)
            if self.take("additional fixed damage", "fixed damage"):
                return self.add(What.EXTRA_DAMAGE, amount=value, thing="fixed damage",
                                helps=False)
            self.need("additional damage")
            return self.add(What.EXTRA_DAMAGE, amount=value, helps=False)
        self.take("additional")
        count = self.number()
        if self.take("decreased", "decrease"):
            stat = self.named_in(STAT_NAMES)
            if not stat:
                raise NotRead("decreased")
            return self.add(What.DEBUFF, thing="Decreased " + stat, helps=False, times=count)
        name = self.named_in(DEBUFF_NAMES) or self._name(start)
        self.take("effects", "effect", "debuffs", "debuff")
        return self.add(What.DEBUFF, thing=name, times=count, helps=False)

    def _debuff_verb(self, thing: str) -> None:
        one = self.add(What.DEBUFF, thing=thing, helps=False)
        if people := self.people():
            self.reach([one], people)
        self.modifiers([one], ("on",))

    def _do_make(self) -> None:
        people = self.people()
        if people and self.take("counterattack"):
            one = self.add(What.COUNTERATTACK, helps=True)
            self.reach([one], people)
            return self.modifiers([one], ())
        if people and self.take("attack with a basic skill"):
            one = self.add(What.EXTRA_ATTACK, helps=True, thing="the basic skill")
            self.reach([one], people)
            return self.modifiers([one], ())
        self.take("then")  # a misspelt "them"
        if people and self.take("enraged"):
            one = self.add(What.BUFF, helps=True, thing="Rage")
            self.reach([one], people)
            return self.modifiers([one], ())
        found = []
        while thing := self.named_in(DEBUFF_NAMES):
            found.append(self.add(What.DEBUFF, thing=thing, helps=False))
            if not (self.at("and") or self.at(",")) or self.word(1) not in DEBUFFS:
                break
            self.i += 1
        if not found:
            raise NotRead("make")
        if people:
            self.reach(found, people)
        self.modifiers(found, ())

    def _do_become(self) -> None:
        name = self.need("enraged", "stealthed")
        one = self.add(What.BUFF, who=Who.SELF, thing="Rage" if name == "enraged" else "Stealth",
                       helps=True)
        self.modifiers([one], ())

    def _do_put(self) -> None:
        people = self.people()
        self.need("to sleep")
        one = self.add(What.DEBUFF, thing="Sleep", helps=False)
        if people:
            self.reach([one], people)
        self.modifiers([one], ())

    def _do_plant(self) -> None:
        self.need("a bomb")
        self.modifiers([self.add(What.DEBUFF, thing="Bomb", helps=False)], ("on",))

    def _do_cause(self) -> None:
        self._do_inflict()

    # Up and down

    def _do_increase(self) -> None:
        self._change(True)

    def _do_decrease(self) -> None:
        self._change(False)

    _do_reduce = _do_decrease

    def _change(self, up: bool) -> None:
        self.up = up
        if self.at("by") and self.last:  # "increases by an additional 35%"
            before = self.last[0]
            one = self.add(before.what, thing=before.thing, helps=before.helps)
            one.who, one.whom = before.who, before.whom
            self.modifiers([one])
            return
        while True:
            whose = self.whose()
            made = []
            while True:
                self.take("the", "their")
                measure = self.named_in(MEASURES)
                if not measure:
                    raise NotRead(self.word() or "nothing to change")
                made.append(self._changed(measure, up))
                if not (self.at("and") or self.at(",")) or not self._measure_ahead(1):
                    break
                self.i += 1
            if whose:
                for one in made:
                    one.who, one.whom = whose
            self.last = made
            if made[0].what in (What.COOLDOWN_DOWN, What.COOLDOWN_UP, What.PENETRATES,
                                What.STAT_UP, What.CHANCE_UP):
                if self.take("of this skill", "of this attack", "for this skill",
                             "of the same skill"):
                    for one in made:
                        one.who = Who.SELF
                        one.if_ = ", ".join(filter(None, (one.if_, "with this skill")))
                elif self.at("of") and self.word(1).startswith("§"):
                    self.i += 1
                    made[0].thing = self.word()
                    self.i += 1
            if made[0].thing in ("fixed damage", "damage dealt") and self.at("of") and (
                    self.word(1).startswith("§")):  # of named skills
                self.i += 2
                if self.at("and") and self.word(1).startswith("§"):
                    self.i += 2
            if self.at("to") and self.word(1).endswith("%"):
                self.i += 1
                made[0].amount, made[0].percent = self.percent(), True
            self.modifiers(made)
            self._and_somebody(made)
            start = self.i  # "increases Attack by 30% and Speed by 20%"
            if not (self.take(", and", "and") and self._measure_ahead() or (
                    self.i == start + 1 and self._whose_measure_ahead())):
                self.i = start
                return

    def _and_somebody(self, made: list[Draft]) -> None:
        """ "... of the caster by 30% and the ally with the highest Attack by 20%"."""
        start = self.i
        if self.take("and the", "and") and (self.words[self.i - 1] != "the" or self._back()) and (
                people := self.people()) and self.at("by"):
            more = [self.add(one.what, thing=one.thing, helps=one.helps) for one in made[:1]]
            self.reach(more, people)
            self.modifiers(more)
        else:
            self.i = start

    def _back(self) -> bool:
        self.i -= 1
        return True

    def _whose_measure_ahead(self) -> bool:
        start = self.i
        found = bool(self.whose() and self._measure_ahead())
        self.i = start
        return found

    def _measure_ahead(self, past: int = 0) -> bool:
        """Whether something to change stands here, and no verb of its own behind it."""
        start = self.i
        self.i += past
        self.take("the")
        found = bool(self.named_in(MEASURES))
        own = self.form() is not None or self.word() in ("is", "are", "of", "does") and (
            self.word() != "of")
        self.i = start
        return found and not own

    def _changed(self, measure: str, up: bool) -> Draft:
        kind, _, about = measure.partition(":")
        if kind == "stat":
            return self.add(What.STAT_UP if up else What.STAT_DOWN, thing=about, helps=up)
        if kind == "cr":
            return self.add(What.PUSH if up else What.PUSH_BACK, helps=up)
        if kind == "cooldown":
            return self.add(What.COOLDOWN_UP if up else What.COOLDOWN_DOWN, helps=not up)
        if kind == "buffs":
            return self.add(What.BUFFS_LONGER if up else What.BUFFS_SHORTER, helps=up)
        if kind == "debuffs":
            return self.add(What.DEBUFFS_LONGER if up else What.DEBUFFS_SHORTER, helps=not up)
        if kind == "suffered":
            return self.add(What.MORE_DAMAGE if up else What.LESS_DAMAGE, thing=about, helps=None)
        if kind == "penetration" and up:
            return self.add(What.PENETRATES, thing="Defense", helps=False)
        if kind == "chance" and up:
            return self.add(What.CHANCE_UP, who=Who.SELF)
        if kind == "cost" and up:
            return self.add(What.STAT_UP, thing=about, helps=False, who=Who.ENEMIES)
        if measure == "grows:healing" and not up:
            return self.add(What.STAT_DOWN, thing="Health recovered", helps=False)
        if kind == "grows" and up:
            return self.add(What.GROWS, thing=about, who=Who.SELF)
        raise NotRead(measure)

    def _do_extend(self) -> None:
        self.take("the", "any")
        whose = self.whose()
        measure = self.take("buffs granted to the caster", "duration of bleed")
        if measure == "buffs granted to the caster":
            one = self.add(What.BUFFS_LONGER, who=Who.SELF, helps=True)
        elif measure == "duration of bleed":
            one = self.add(What.DEBUFFS_LONGER, thing="Bleed", helps=False)
            self.need("inflicted")
            return self.modifiers([one], ("on",))
        else:
            named = self.named_in(MEASURES)
            if named not in ("buffs", "debuffs"):
                raise NotRead("extend")
            one = self._changed(named, True)
            if self.take("except for those which prevent movement"):
                one.if_ = _NOT_MOVING
        if whose:
            one.who, one.whom = whose
        self.take("granted")
        self.modifiers([one])
        if self.take(", except for those which prevent the enemy from moving"):
            one.if_ = _NOT_MOVING

    def _do_reset(self) -> None:
        if self.take("this skill's cooldown"):
            return self.modifiers([self.add(What.COOLDOWN_RESET, helps=True, who=Who.SELF,
                                            thing="this skill")])
        whose = self.whose()
        self.take("the", "all")
        self.need("skill cooldowns", "skill cooldown", "cooldowns", "cooldown")
        one = self.add(What.COOLDOWN_RESET, helps=True)
        if whose:
            one.who, one.whom = whose
        if self.take("of this skill", "for this skill"):
            one.thing, one.who = "this skill", Who.SELF
        elif self.at("of") and self.word(1).startswith("§"):
            one.thing, one.who = self.word(1), Who.SELF
            self.i += 2
        self.modifiers([one])

    # Health

    def _do_recover(self) -> None:
        self.up = None
        one = self.add(What.HEAL, helps=True)
        start = self.i
        if (people := self.people()) and self.take("to max health"):
            self.reach([one], people)
            one.amount, one.percent = 100, True
            return self.modifiers([one], ())
        self.i = start
        if whose := self.whose():
            one.who, one.whom = whose
        else:
            self.take("the")
        if (value := self.percent()) is not None:
            one.amount, one.percent = value, True
            if self.take("of the caster's max health"):  # its own, as what follows shows
                one.who = Who.SELF
                self.meet((Who.SELF, ""))
                return self.modifiers([one])
        if self.take("focus"):
            one.what, one.thing, one.who = What.GAIN, "Focus", Who.SELF
            return self.modifiers([one], ())
        self.need("health")
        self.modifiers([one])

    def _do_heal(self) -> None:
        one = self.add(What.HEAL, helps=True)
        if people := self.people():
            self.reach([one], people)
        self.modifiers([one], ())

    def _do_revive(self) -> None:
        one = self.add(What.REVIVE, helps=True)
        if people := self.people():
            self.reach([one], people)
        if self.take("to", "with"):
            if (value := self.percent()) is not None:
                self.need("health")
                one.amount, one.percent = value, True
            else:
                self.i -= 1
        if self.take("as a"):  # what it looks like then
            while self.i < self.end and self.word().isalpha() and self.word() != "for":
                self.i += 1
        self.modifiers([one], ())

    def _do_sacrifice(self) -> None:
        self._health_cost()

    def _health_cost(self) -> None:
        value = self.percent()
        if value is None or not self.take(
                "of the caster's current health", "of current health", "of the caster's health",
                "health"):
            raise NotRead("health")
        self.modifiers([self.add(What.HEALTH_COST, who=Who.SELF, amount=value, percent=True)], ())

    # Counted things: Focus, Fighting Spirit, Soul

    def _do_gain(self) -> None:
        self._resource(What.GAIN)

    _do_acquire = _do_gain

    def _do_consume(self) -> None:
        if self.word().endswith("%"):
            return self._health_cost()
        self._resource(What.SPEND)

    def _do_remove(self) -> None:
        self._resource(What.TAKE)

    def _resource(self, what: What) -> None:
        if what is What.SPEND and self.take("all health"):
            return self.modifiers([self.add(What.HEALTH_COST, who=Who.SELF, amount=100,
                                            percent=True)], ())
        whole = self.take("it all", "all", "maximum", "double the amount of")
        value = None if whole else self.number()
        self.take("additional")
        value = self.number() if value is None and not whole or value == 1 and (
            self.word().isdigit()) else value
        self.take("additional")
        name = self.named_in(RESOURCE_NAMES)
        if not name and whole in ("it all", "all") and self.word() in ("", ",", "to", "and"):
            # Of what the condition speaks of, as in "when Focus is full, consumes it all".
            name = next((name for word, name in RESOURCES.items() if word in self.state), "")
            if not name and (match := _STACKED.search(self.state)):
                name = match[1].title()
        if not name and value and self.word().isalpha() and self.word(1) == "to":
            name = self.raw[self.i]  # something only this hero has
            self.i += 1
        if not name:
            raise NotRead("resource")
        one = self.add(what, thing=name, amount=value, times=None if not whole else (
                           2 if whole.startswith("double") else ALL),
                       who=None if what is What.TAKE else Who.SELF,
                       helps=False if what is What.TAKE else None)
        self.last = [one]
        self.modifiers([one], ("from",) if what is What.TAKE else ())

    # Setting other things off

    def _do_activate(self) -> None:
        if self.take("the same skill as an extra attack"):
            one = self.add(What.EXTRA_ATTACK, who=Who.SELF, thing="the same skill")
            return self.modifiers([one], ())
        self.take("a", "the")
        if not self.word().startswith("§"):
            raise NotRead("activate")
        one = self.add(What.ACTIVATE, thing=self.word(), who=Who.SELF)
        self.i += 1
        if self.take("instead of"):
            self.i += 1
            one.what = What.REPLACE
        self.take("again", "once more")
        self.take("on", "against")
        if person := self.whom():
            one.whom = person[1]
            self.meet(person)
        self.modifiers([one], ())
        if self.take("instead"):
            one.what = What.REPLACE

    _do_use = _do_take = _do_activate

    def _do_trigger(self) -> None:
        if self.take("a counterattack", "counterattacks"):
            one = self.add(What.COUNTERATTACK, helps=True)
        else:
            self.need("a dual attack", "dual attack")
            one = self.add(What.DUAL_ATTACK, helps=True)
        self.modifiers([one], ("from",))

    def _do_counterattack(self) -> None:
        one = self.add(What.COUNTERATTACK, who=Who.SELF)
        if self.take("with"):
            if not self.word().startswith("§"):
                raise NotRead("counterattack with")
            one.thing = self.word()
            self.i += 1
        self.modifiers([one], ())

    def _do_adopt(self) -> None:
        self.need("a counterattacking stance")
        self.modifiers([self.add(What.BUFF, thing="Counterattack", who=Who.SELF, helps=True)], ())

    def _immune(self) -> None:
        while True:
            thing = self.take("buffs and debuffs", "debuffs which prevent movement", "debuffs")
            if not thing:
                if self.take("decreased", "decrease"):
                    stat = self.named_in(STAT_NAMES)
                    if not stat:
                        raise NotRead("immune")
                    thing = "Decreased " + stat
                elif not (thing := self.named_in(DEBUFF_NAMES)):
                    raise NotRead("immune")
            for one in ("buffs", "debuffs") if thing == "buffs and debuffs" else (thing,):
                self.add(What.IMMUNE, thing=one, who=Who.SELF)
            start = self.i
            if not self.take(", and", "and", ",") or self.word() in STARTS or (
                    self.word() not in DEBUFF_NAMES and self.word() not in (
                        "decreased", "decrease", "debuffs")):
                self.i = start
                break
