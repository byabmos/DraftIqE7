"""One whole sentence of a skill text: conditions, colour, and one action after the other."""

from dataclasses import replace

from draftiqe7.skills.conditions import STARTS
from draftiqe7.skills.cursor import MEANT, Draft, NotRead, Person
from draftiqe7.skills.model import ALL, What, When, Who
from draftiqe7.skills.phrases import STARTS as PHRASE_STARTS
from draftiqe7.skills.phrases import limit, phrase
from draftiqe7.skills.verbs import AS_DEBUFF, Verbs
from draftiqe7.skills.words import ADVERBS, COLOUR, EFFECTIVE, FLOURISHES, HITS, MEASURES, VERBS

_NOBODY = frozenset({
    *PHRASE_STARTS, *ADVERBS, *COLOUR, *HITS, *FLOURISHES, "an", "each", "one", "two", "three",
    "their", "its", "fully", "successful", "critical", "all", "every", "for", "caster"})
_ONLY_FIRST = frozenset({*VERBS, "buffs", "gets", "becomes"})  # no colour later in a sentence
_NOT_MOVING = "not those which prevent movement"
_SHOWING = frozenset({
    "exploding", "leaping", "shooting", "piercing", "delivering", "descending", "calling",
    "performing"})


class Sentence(Verbs):
    """Reads one whole sentence into drafts, or raises `NotRead`."""

    def read(self) -> list[Draft]:
        while self.lead():
            pass
        self.take("additionally ,")
        if self.word() == "after" and self.form(1) == "ing" and self.word(1) not in (
                "using", "attacking", "suffering", "evading"):
            self.i += 1
        if self.word() == "after" and self.word(1) in _SHOWING:
            self.i += 2
            self.i = self.colour_end()
            self.need(",")
        if self.word() == "before" and self.word(1) in _SHOWING:
            self.i += 2
            self.take(",")
        self._somebody()
        if not self.colour():
            self.action()
        while self.i < self.end:
            self.join()
            if not self.colour():
                self.action()
        self.settle()
        return self.drafts

    def _somebody(self) -> None:
        """ "Rhianna dispels ...": a part of the hero or a companion does it. Past the name."""
        if self.word(1) == "&" and self.form(3) == "":  # two of them: "A & B attack ..."
            self.i += 3
            return
        for n in range(1, 4):
            word = self.word(n - 1)
            if not word.isalpha() or word in VERBS or word in EFFECTIVE or word in STARTS or (
                    word in _NOBODY or word in MEASURES):
                return
            if self.form(n) == "s" or self.word(n) in HITS or n == 1 and self.word(1) == "all":
                self.i += n
                return

    def join(self) -> None:
        """What stands between two actions."""
        comma = self.take(",")
        word = self.take("and", "before", "after", "but", "while", "then", "to")
        if not comma and not word and self.word() not in ("with", "a", "an"):
            raise NotRead(self.word())
        if (comma or word != "and") and self.form() != "":  # "to heal, cleanse and push all"
            self.group += 1
        if comma and not word and self.word() == "the":  # "the flame of X, the magic lantern, ..."
            end = self.colour_end()
            if self.words[end:end + 1] != [","]:
                raise NotRead("the")
            self.i = end + 1
        # "Has a 50% chance to grant X before making them counterattack": both come or neither.
        self.fresh = not comma and word == "before" and self.chance is not None
        while self.lead():
            pass

    # Colour

    def colour(self) -> bool:
        """How a skill looks, before it says what it does: "With holy light, ..."."""
        word = self.word()
        if word in PHRASE_STARTS and phrase(" ".join(self.words[self.i:])):
            return False
        if word not in VERBS and word not in HITS and not self._subject_ahead():
            for n in range(1, 6):  # "Something of the deep rises, ..."
                if self.word(n) in FLOURISHES and self.word(n) not in _ONLY_FIRST:
                    word = self.word(n)
                    break
                if self.word(n) in VERBS or self.word(n) in ("", ",") or (
                        self.word(n) in EFFECTIVE):
                    break
        if word in ADVERBS and self.word(1) not in VERBS:
            self.i += 1
            return self.colour()
        if word in ("uses", "using", "becomes", "takes") and self._names_a_skill():
            return False
        if word not in COLOUR and word not in HITS and word not in FLOURISHES or self._chance(
                look=True):
            return False
        start = self.i
        self.i += 1
        end = self.colour_end(people=True)
        self.i = start
        person = self.mentioned(end)
        to = self.take("to")
        foe = person and (person[0] == MEANT or person[0] is not MEANT and person[0].hostile)
        if word in HITS and foe and not (to and self.word() in ("attack", "attacks")):
            one = self.add(What.ATTACK, helps=False, hit=True)
            one.who, one.whom = person if person[0] != MEANT else self.foe or (Who.ENEMY, "")
            self.foe = self.here = one.who, one.whom
            self.last = [one]
            if self.i < self.end and not to:
                self.modifiers([one], ())
                return True
        if self.i >= self.end:
            if word in COLOUR:
                raise NotRead(word)
            if not self.drafts:
                raise NotRead(word)
            return True
        if self.take(","):
            self.take("and", "before", "then")
        elif self.at("by") and self.form(1) == "ing":
            self.i += 1
        elif not to:
            self.take("and", "before", "then", "in order to")
        while self.lead():
            pass
        self.action()
        return True

    def _names_a_skill(self) -> bool:
        word = self.word(1)
        return word.startswith("§") or word in ("a", "the", "an") and self.word(2).startswith(
            "§") or word in ("enraged", "stealthed")

    # Actions

    def action(self) -> None:
        while self.word() in ADVERBS and self.word() != "fully":
            self.i += 1
        self._chance()
        if self.word() in PHRASE_STARTS or self.word().startswith("§"):
            if self._phrase():
                return
        found = VERBS.get(self.word())
        if self.take("fully"):
            return self._fully()
        if self.word() in _SHOWING:  # "before delivering a powerful blow"
            self.i += 1
            self.i = self.colour_end()
            return
        if self.take("granted", "be granted"):
            return self._grant([(Who.SELF, "")])
        if self.at("up to") and self.word(3) == "injuries":
            return self._do_inflict()
        if self.word().startswith("§") and self.form(1) == "s":  # one of two forms of a hero
            self.state = ", ".join(filter(None, (self.state, f"as {self.word()}")))
            self.i += 1
            return self.action()
        if found and found[1] in ("", "ing") and not self.fresh and self._subject_ahead():
            found = None
        if found is None:
            if not self._subject():
                raise NotRead(self.word())
            return
        verb, form = found
        if form == "ed" and not self.fresh and self.i:
            raise NotRead(self.word())
        if form != "" and not self.fresh:
            self.chance = None
        self.fresh, self.bare = False, form == ""
        self.i += 1
        if verb in AS_DEBUFF:
            return self._debuff_verb(AS_DEBUFF[verb])
        rule = getattr(self, "_do_" + verb, None)
        if rule is None:
            raise NotRead(verb)
        rule()

    def _subject_ahead(self) -> bool:
        """ "Attack increases by 30%": here it is the stat."""
        start = self.i
        found = self.named_in(MEASURES) and (self.word() in (
            "increases", "increase", "decreases", "is", "are") or self.word() == "and" and (
                self.word(1) in MEASURES and self.word(1) != "attack"))
        self.i = start
        return bool(found)

    def _phrase(self) -> bool:
        rest = " ".join(self.words[self.i:])
        if found := limit(rest):
            if not found[0] and self.drafts:
                for one in self.drafts:
                    one.limit = found[1]
                self.i = self.end
                return True
        if not (read := phrase(rest)):
            return False
        for one in read[0]:
            one.group, one.if_ = self.group, self.state
            one.whens = one.whens or self.whens
        self.drafts += read[0]
        self.i += read[1]
        self.last = read[0]
        self.modifiers(self.last, ())
        return True

    def _fully(self) -> None:
        """ "Fully" is an amount: all of the cooldown, all of the Health."""
        before = len(self.drafts)
        self.action()
        for one in self.drafts[before:before + 1]:
            if one.what not in (What.COOLDOWN_UP, What.COOLDOWN_DOWN, What.HEAL, What.GAIN,
                                What.COOLDOWN_RESET):
                raise NotRead("fully")
            one.times = ALL
            if one.what is What.HEAL:
                one.amount, one.percent = 100, True

    # Sentences that begin with who or what

    def _subject(self) -> bool:
        if self.take("a critical hit will have", "a critical hit has", "a critical hit will",
                     "a critical hit"):
            self.whens = (When.CRITS,)
            self.action()
            return True
        if self.take("a successful attack will", "a successful attack"):
            against = ""
            while self.at("against") or against and self.form() != "s":
                if self.i >= self.end or self.word() == ",":
                    raise NotRead("against")
                against += " " + self.word()
                self.i += 1
            self.state = ", ".join(filter(None, (
                self.state, "if the attack hits" + (against if len(against) > 9 else ""))))
            while self.lead():
                pass
            self.action()
            return True
        if self.take("immune to"):
            self._immune()
            return True
        if self.take("the caster", "caster") and (self.form() == "s" or self.word() == "is"):
            if self.take("is granted"):
                self._grant([(Who.SELF, "")])
                return True
            before = len(self.drafts)
            self.action()
            for one in self.drafts[before:]:
                if one.helps and one.who is None:
                    one.who = Who.SELF
            return True
        if self.take("is granted"):
            self._grant([])
            return True
        if self.take("all allies recover", "all allies"):
            if self.words[self.i - 1] == "recover":
                self._do_recover()
                self.drafts[-1].who = Who.ALLIES
                return True
            if self.take("absorb"):
                one = self.add(What.HEAL, who=Who.ALLIES, grows="damage dealt", helps=True)
                one.amount, one.percent = self.percent(), True
                self.need("of the damage they inflict as health")
                return True
            self.need("receive")
            one = self.add(What.LESS_DAMAGE, who=Who.ALLIES, amount=self.percent(), percent=True,
                           thing="attacks that target all allies", helps=True)
            self.need("less damage from attacks that target all allies")
            return True
        return self._what_changes()

    def _what_changes(self) -> bool:
        """ "Damage dealt increases proportional to ..."."""
        whose = self.whose()
        self.take("the")
        subjects = []
        while measure := self.named_in(MEASURES):
            subjects.append(measure)
            if not self.take("and the", "and", ", and", ","):
                break
        if not subjects:
            return False
        if subjects == ["cooldown"]:
            self.take("for this skill", "of this skill")
        before: list[Person] = []
        if self.take("of"):
            before = self.people()
        if subjects == ["suffered"] and self.take("in one attack does not exceed"):
            one = self.add(What.DAMAGE_CAP, who=Who.SELF, amount=self.percent(), percent=True)
            self.need("of max health")
            self.modifiers([one], ())
            return True
        self.take("is", "are")
        up = True
        if self.take("decreases", "decrease", "decreased"):
            up = False
        elif self.take("increases", "increase", "increased", "extended"):
            pass
        elif not (self.at("proportional to") and all(s.startswith("grows") for s in subjects)):
            raise NotRead("subject")
        made = [self._changed(subject, up) for subject in subjects]
        self.last, self.up = made, up
        if whose:
            for one in made:
                one.who, one.whom = whose
        if before:
            self.reach(made, before)
        self.modifiers(made)
        if self.take(", with additional damage increase"):
            made[-1].own = True
            self.modifiers([self.add(What.STAT_UP, thing="damage dealt", who=Who.SELF)], ())
        for one in made:
            if one.grows and one.what is What.STAT_UP and one.thing == "damage dealt":
                one.what, one.thing = What.GROWS, "damage"
        return True

    # At the end

    def settle(self) -> None:
        """What a later part of the sentence says about an earlier one: how long, and whom."""
        for n in range(len(self.drafts) - 2, -1, -1):
            one, after = self.drafts[n], self.drafts[n + 1]
            if one.group != after.group:
                continue
            if one.turns is None and after.turns and self._can_last(one) and (
                    self._can_last(after)):
                one.turns = after.turns
            if one.who is None and one.helps is not None and one.helps is after.helps and (
                    after.who not in (None, MEANT)) and not (one.foe and not one.helps) and (
                    one.what, one.thing) != (after.what, after.thing) and (
                    one.bare or one.amount is None):
                one.who, one.whom, one.people = after.who, after.whom, after.people
        friends: tuple[Person, ...] = (self.first,) if self.first else ()
        named = self.named if self.named and self.named.friendly else None
        for one in list(self.drafts):
            if one.who is None or one.who == MEANT:
                if one.helps is False:
                    one.who, one.whom = one.foe or one.before or (Who.ENEMY, "")
                elif one.who == MEANT:
                    one.who, one.whom = friends[0] if friends else (named or Who.ALLY, "")
                elif one.what is What.LESS_DAMAGE and named:
                    one.who = named
                else:
                    self._for_each(one, friends or ((Who.SELF, ""),))
            if one.helps and one.who.friendly:
                friends = one.people or ((one.who, one.whom),)
            self._name_change(one)

    def _for_each(self, one: Draft, people: tuple[Person, ...]) -> None:
        """The same for everybody named last, as in "heals an ally and the caster, granting"."""
        one.who, one.whom = people[0]
        one.people = people
        at = self.drafts.index(one) + 1
        for who, whom in people[1:]:
            other = replace(one, who=who, whom=whom)
            self._name_change(other)
            self.drafts.insert(at, other)

    @staticmethod
    def _can_last(one: Draft) -> bool:
        return one.what in (What.BUFF, What.DEBUFF, What.BARRIER) and (
            "Nullifier" not in one.thing) or (
            one.what in (What.STAT_UP, What.STAT_DOWN) and one.amount is None and not one.grows
            and one.thing != "damage dealt")

    @staticmethod
    def _name_change(one: Draft) -> None:
        """ "Increases Attack for 2 turns" is a buff, "increases Attack by 30%" is none."""
        if one.what in (What.STAT_UP, What.STAT_DOWN) and one.amount is None and (
                one.most is None and not one.grows) and one.thing != "damage dealt" and not (
                    one.turns is None and (one.people or one.foe and not one.helps)):
            if one.turns is None:
                raise NotRead("for how long")
            up = one.what is What.STAT_UP
            one.what = What.BUFF if up else What.DEBUFF
            one.thing = ("Increased " if up else "Decreased ") + one.thing
