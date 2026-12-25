"""Reading one sentence word by word: the parts that stand in every kind of sentence.

`verbs` adds what the verbs mean, and `sentence` puts it together. Whatever does not fit raises
`NotRead`, and then the whole sentence is unread.
"""

import re
from dataclasses import dataclass, field, replace

from draftiqe7.skills.conditions import STARTS, Condition, condition, unknown
from draftiqe7.skills.model import What, When, Who
from draftiqe7.skills.words import ADVERBS, EFFECTIVE, NUMBERS, SPELLING, STATS, VERBS, Names

_TOKENS = re.compile(r"§\d+|\d+(?:-\d+)?%?|[a-z][a-z'\-]*|[^\s\w]", re.IGNORECASE)
_WHO_STARTS = frozenset({
    "the", "an", "a", "all", "one", "two", "three", "each", "ally", "allies", "enemy", "enemies",
    "caster", "them", "random", "every", "other", "dead", "itself", "fire", "ice", "earth", "light",
    "dark", "debuffed"})
_STAT = "(?:attack|max health|health|combat readiness|speed|defense)"
_NOT_IT = "(?: except(?: for)? the caster)?"
_WHO = tuple((pattern, who) for pattern, who in (
    (r"(?:the )?caster|itself", Who.SELF),
    (r"all heroes except for the caster", Who.OTHERS), (r"all heroes", Who.EVERYBODY),
    (r"all (?:the )?dead allies", Who.DEAD_ALLIES),
    (r"(?:one|a|two) (?:random )?dead (?:ally|allies)", Who.DEAD_ALLY),
    (r"(?:all )?allies except(?: for)? the caster|all other allies", Who.OTHER_ALLIES),
    (r"all allies granted [a-z]+", Who.SOME_ALLIES),
    (r"debuffed allies|allies inflicted with debuffs", Who.SOME_ALLIES),
    (r"an ally inflicted with a debuff", Who.ALLY),
    (r"all (?:the )?allies|allies", Who.ALLIES),
    (rf"(?:a|one) random ally{_NOT_IT}", Who.RANDOM_ALLY),
    (rf"the foremost ally{_NOT_IT}", Who.FRONT_ALLY),
    (rf"the ally in the back row{_NOT_IT}", Who.BACK_ALLY),
    (rf"(?:the|an) ally{_NOT_IT} with the (?:highest|lowest) {_STAT}{_NOT_IT}",
     Who.ALLY_BY_STAT),
    (r"(?:the )?two (?:random )?allies(?: with the lowest health)?|(?:all )?(?:fire|ice|earth|"
     r"light|dark) elemental allies", Who.SOME_ALLIES),
    (r"all enemies except for the target", Who.SOME_ENEMIES),
    (r"the enemy target|the enemy caster", Who.ENEMY),
    (r"all remaining enemies", Who.ENEMIES), (r"the targeted ally|the ally target", Who.ALLY),
    (r"(?:an|one|each|the) ally except for the caster", Who.OTHER_ALLY),
    (r"(?:an|one|the|each) ally", Who.ALLY),
    (r"all (?:the )?enemies|each enemy|enemies", Who.ENEMIES),
    (r"(?:a|one) random enemy", Who.RANDOM_ENEMY),
    (r"the foremost enemy(?: hero)?", Who.FRONT_ENEMY),
    (r"the enemy in the back row", Who.BACK_ENEMY),
    (rf"the (?:enemy|target) with the (?:highest|lowest) {_STAT}", Who.ENEMY_BY_STAT),
    (r"all of them", Who.ENEMIES),
    (r"(?:two|three) (?:random )?enemies(?: including the target)?", Who.SOME_ENEMIES),
    (r"the attacker", Who.ATTACKER),
    (r"(?:the|an|one) enemy", Who.ENEMY)))
_NEXT_WHO = re.compile("|".join(f"(?P<g{n}>(?:{pattern})(?![\\w'\\-]))"
                                for n, (pattern, _) in enumerate(_WHO)))
_WHOSE = {"caster's": Who.SELF, "enemy's": Who.ENEMY, "ally's": Who.ALLY, "allies'": Who.ALLIES,
          "enemies'": Who.ENEMIES}
_WEAPONS = frozenset({"bomb", "target", "seal", "poison", "burn", "curse"})  # here only things
MEANT = "meant"  # "the target" or "them": whoever was named before


class NotRead(Exception):
    """No rule reads this part."""


Person = tuple[Who | str, str]


@dataclass(eq=False)
class Draft:
    """A fact in the making."""

    what: What
    who: Who | str | None = None  # None: this part of the sentence names nobody
    whom: str = ""
    thing: str = ""
    amount: float | None = None
    most: float | None = None
    percent: bool = False
    turns: int | None = None
    chance: int | None = None
    times: int | None = None
    grows: str = ""
    helps: bool | None = None  # meant for one's own side, for the other, or for nobody
    people: tuple[Person, ...] = ()  # everybody named with it
    foe: Person | None = None  # the enemy this sentence named last before it
    before: Person | None = None  # or a sentence before did
    bare: bool = False  # said with the plain verb, as in "to heal, push and shield all allies"
    hit: bool = False  # an attack said in other words
    own: bool = False  # has a condition of its own
    group: int = 0  # what a mere "and" joins shares its turns and whom it reaches
    whens: tuple[When, ...] = ()
    if_: str = ""
    limit: str = ""


@dataclass
class Context:
    """What the sentences before it in the same skill were about."""

    foe: Person | None = None
    friend: Person | None = None  # whom of one's own side a skill was used on
    drafts: list[Draft] = field(default_factory=list)


def tokens(text: str) -> list[str]:
    """The words, numbers and signs of a sentence, in small letters and spelt right."""
    return [SPELLING.get(word, word) for word in map(str.casefold, _TOKENS.findall(text))]


class Cursor:
    def __init__(self, text: str, about: Context) -> None:
        self.raw, self.words = _TOKENS.findall(text), tokens(text)
        self.i, self.end = 0, len(self.words)
        self.about, self.foe = about, about.foe
        self.here: Person | None = None  # the enemy named in this sentence
        self.friend: Person | None = None  # the last one named in this sentence
        self.first: Person | None = None  # the one named before any action
        self.named: Who | None = None  # whom the condition is about
        self.drafts: list[Draft] = []
        self.whens: tuple[When, ...] = ()
        self.state = ""
        self.group = 0

    # Words

    def at(self, phrase: str) -> bool:
        words = phrase.split()
        return self.words[self.i:self.i + len(words)] == words

    def take(self, *phrases: str) -> str:
        """The first of these phrases that stands here, and past it."""
        for phrase in phrases:
            words = phrase.split()
            if self.words[self.i:self.i + len(words)] == words:
                self.i += len(words)
                return phrase
        return ""

    def need(self, *phrases: str) -> str:
        if found := self.take(*phrases):
            return found
        raise NotRead(phrases[0])

    def word(self, ahead: int = 0) -> str:
        at = self.i + ahead
        return self.words[at] if at < self.end else ""

    def form(self, ahead: int = 0) -> str | None:
        """The form of a verb standing there, or None if there is no verb."""
        found = VERBS.get(self.word(ahead))
        return found[1] if found else None

    def named_in(self, names: Names) -> str:
        """The longest name of a list that stands here, and past it."""
        for words, meaning in names.get(self.word(), ()):
            if self.words[self.i:self.i + len(words)] == list(words):
                self.i += len(words)
                return meaning
        return ""

    # Numbers

    def number(self) -> int | None:
        """A number in figures or as a word, and past it."""
        word = self.word()
        if word.isdigit():
            self.i += 1
            return int(word)
        if word in NUMBERS:
            self.i += 1
            return NUMBERS[word]
        return None

    def percent(self) -> int | None:
        word = self.word()
        if word.endswith("%") and word[:-1].isdigit():
            self.i += 1
            return int(word[:-1])
        return None

    # Whom

    def whom(self) -> Person | None:
        word = self.word()
        if word not in _WHO_STARTS:
            return None
        if not self.at("the target with") and self.take(
                "the target", "them", "the targets", "each by"):
            self.i -= self.words[self.i - 1] == "by"
            return MEANT, ""
        found = _NEXT_WHO.match(" ".join(self.words[self.i:self.i + 16]))
        if not found:
            return None
        self.i += len(found[0].split())
        return _WHO[int(found.lastgroup[1:])][1], found[0]

    def people(self) -> list[Person]:
        """One, or two as in "the caster and the ally in the back row"."""
        if (one := self.whom()) is None:
            return []
        start = self.i
        if self.take("and") and (other := self.whom()) and (
                Who.SELF in (one[0], other[0]) or other[0] is Who.OTHER_ALLIES
                or one[0] == MEANT and other[0] is Who.ALLY_BY_STAT):
            return [one, other]
        self.i = start
        return [one]

    def whose(self) -> Person | None:
        """ "the caster's", "their"."""
        start = self.i
        self.take("the", "an")
        word = self.word()
        if word in _WHOSE:
            self.i += 1
            return _WHOSE[word], ""
        if word in ("target's", "their", "targets'"):
            self.i += 1
            return MEANT, ""
        self.i = start
        return None

    def meant(self, person: Person, helps: bool) -> Person:
        """Who "the target" is: whoever was named last on the side the action is for."""
        if person[0] != MEANT:
            return person
        if not helps:
            return self.foe or (Who.ENEMY, "")
        named = self.named if self.named and self.named.friendly else Who.ALLY
        return self.friend or (named, "")

    def meet(self, person: Person) -> None:
        """Remember who was named, for "the target" and "them"."""
        if isinstance(person[0], Who):
            if person[0].hostile:
                self.foe = self.here = person
            elif person[0].friendly:
                self.friend = person
                if not self.drafts:
                    self.first = person

    # What follows an action: whom, how much, for how long

    def modifiers(self, made: list[Draft], whom: tuple[str, ...] = ("of", "to", "on", "from")
                  ) -> None:
        """Everything after an action that says more about it. `whom`: the words that lead to
        whom it reaches."""
        while self.i < self.end and self._modifier(made, whom):
            pass

    def _modifier(self, made: list[Draft], whom: tuple[str, ...]) -> bool:
        word, start = self.word(), self.i
        if made[0].what is What.LESS_DAMAGE and self.take("for all allies except for the caster"):
            made[0].who, made[0].whom = Who.OTHER_ALLIES, ""
            return True
        if word in whom or word == "against":
            self.i += 1
            if people := self.people():
                self.reach(made, people)
                return True
            self.i = start
        if word == "for" and self.form(1) is None:
            self.i += 1
            self.take("an additional")
            count = self.number()
            if count is not None and self.take("turns", "turn"):
                for one in made:
                    one.turns = count
                return True
            self.i = start
        if word == "by" and self._by(made):
            return True
        if (word == "up" or word == "," and self.word(1) == "up" or word == "by" and (
                self.word(1) == "up") or self.at(", by up")) and self.take(
                ", by up to",
                "up to a maximum of", "up to", ", up to a maximum of", ", up to", "by up to"):
            most = self.percent()
            if most is None and (most := self.number()) is None:
                raise NotRead("up to")
            if self.word() == "injuries":
                raise NotRead("injuries")
            for one in made:
                one.most = most
                one.percent = one.percent or self.words[self.i - 1].endswith("%")
            return True
        if word == "(":
            return self._bracket(made)
        if self.take("proportional to", "in proportion to", "according to", "equivalent to"):
            share = self.percent()
            if share is not None:
                self.need("of")
            grows = self.scale()
            for one in made:
                one.grows = grows
                if share is not None:
                    one.amount, one.percent = share, True
            return True
        if self.word(1) == "times" and (count := self.number()):
            self.i += 1
            for one in made:
                one.times = count
            return True
        if self.take("proportionally"):
            for one in made:
                one.grows = "the difference"
            return True
        if self.take("once each", "once", "twice"):
            for one in made:
                one.times = 2 if self.words[self.i - 1] == "twice" else 1
            return True
        if self.at("each") and self.word(1) != "time":
            self.i += 1
            return True
        if self.take(", with penetration rate increasing"):
            return True
        if self.take("with the same skill as an extra attack"):
            made[0].thing = "extra attack"
            return True
        if self.take("equal to"):
            grows = self.scale()
            for one in made:
                one.grows = grows
            return True
        if self.take("instead of soul", "instead") or self.take("based on the target's class"):
            said = {"instead": "instead", "soul": "instead of Soul"}.get(
                self.words[self.i - 1], "by the target's class")
            for one in made:
                one.if_ = ", ".join(filter(None, (one.if_, said)))
            return True
        if self.at("suffered from") or word == "from" and self.word(2) == "elemental":
            self.take("suffered")
            if self.word(2) != "elemental" or self.word(3) != "enemies":
                raise NotRead("from")
            for one in made:
                one.thing = f"{self.word(1).capitalize()} enemies"
            self.i += 4
            return True
        if word == "from" and self.i + 2 == self.end and self.raw[-1][:1].isupper() and (
                made[0].what is What.DUAL_ATTACK):
            for one in made:  # a hero by name
                one.who, one.whom = Who.ALLY, self.raw[-1]
            self.i = self.end
            return True
        if self.take("as an extra attack", "as an extra skill", "as an extra effect"):
            for one in made:
                one.thing = one.thing or "extra attack"
            return True
        if self.take("at the end of the turn"):
            for one in made:
                one.if_ = "at the end of the turn"
            return True
        if (word in STARTS or word in ("with", "as")) and (found := self.condition()):
            group = made[0].group  # "A and B when attacked" is about both
            for one in [*made, *(d for d in self.drafts if d not in made and d.group == group
                                 and not d.own and not d.people
                                 and (d.what, d.thing) != (made[0].what, made[0].thing)
                                 and not found.state.startswith("regardless"))]:
                one.whens = found.whens or one.whens
                one.if_ = ", ".join(filter(None, (one.if_, found.state)))
                one.own = True
            self.named = found.about or self.named
            return True
        if word in ("with", "by", "using", "through") and not self._share_ahead():
            start = self.i
            self.i += 1
            end = self.colour_end()
            if end == self.i or any(self.words[n] in ("enemy", "enemies", "caster", "target")
                                    for n in range(self.i, end)):
                self.i = start
                return False
            self.i = end
            return True
        return False

    def _share_ahead(self) -> bool:
        """ "With a 50% chance": the beginning of the next action."""
        return self.word(1).endswith("%") or self.word(1) in ("a", "an") and (
            self.word(2).endswith("%") or self.word(2) in ("(", "additional"))

    def _by(self, made: list[Draft]) -> bool:
        start = self.i
        self.i += 1
        more = self.take("an additional", "a random amount between", "an amount between",
                         "a maximum of", "up to", "a random amount")
        if (value := self.percent()) is None:
            if self.word() == "1-3" and self.word(1) == "turns":
                self.i += 2
                for one in made:
                    one.amount, one.most = 1, 3
                return True
            figure = self.word().isdigit()
            value = self.number()
            if value is None or not (self.take("turns", "turn") or figure):
                self.i = start
                return False
            for one in made:
                one.amount = value
            return True
        most = None
        if "between" in more:
            self.need("and")
            if (most := self.percent()) is None:
                raise NotRead("between")
        for one in made:
            one.percent, one.amount, one.most = True, value, most
            if more in ("up to", "a maximum of"):
                one.amount, one.most = None, value
        if self.take("of ally"):
            self.reach(made, [(Who.ALLY, "")])
        elif self.take("of"):
            grows = self.scale()
            for one in made:
                one.grows = grows
        return True

    def _bracket(self, made: list[Draft]) -> bool:
        """What stands in brackets is about the thing right before them."""
        if self.take("( greater )"):
            made[-1].thing += " (Greater)"
            return True
        if self.take("( proportional to"):
            made[-1].grows = self.scale()
            self.need(")")
            return True
        return False

    def reach(self, made: list[Draft], people: list[Person]) -> None:
        helps = made[0].helps is not False
        people = [self.meant(person, helps) for person in people]
        for person in people:
            self.meet(person)
        for one in list(made):
            one.who, one.whom = people[0]
            one.people = tuple(people)
            for who, words in people[1:]:
                other = replace(one, who=who, whom=words)
                made.append(other)
                self.drafts.append(other)

    _SCALES = re.compile(
        r"(?:the )?amount of combat readiness (?:reduced|increased)|"
        r"(?:the )?(?:amount of )?(?:the )?(?:caster's |target's |enemy's |ally's |targets' )?"
        r"(?:current |lost |consumed |remaining )?"
        rf"(?:{'|'.join(sorted(STATS, key=len, reverse=True))}|combat readiness|level|"
        r"fighting spirit|soul|focus|injuries)(?: ratio| inflicted| consumed)?|"
        r"(?:the )?damage (?:dealt|suffered)|(?:the )?caster and (?:the target|enemy)'s speed|"
        r"(?:the )?number of (?:buffs|debuffs|bleeding effects|critical hits made|attacks|"
        r"[a-z ]+? stacks|attacked allies)(?: (?:inflicted on|granted to) (?:the |an |all )?"
        r"(?:caster|target|enemy|enemies|allies))?|the difference|"
        r"(?:the )?(?:amount decreased|consumption)|injuries inflicted on the target")

    def scale(self) -> str:
        """What the strength of something is proportional to: one thing, or two."""
        said = self._one_scale()
        start = self.i
        if self.take("and"):
            try:
                also = self._one_scale()
            except NotRead:
                also = ""
            if also and self.form() is None and self.word() not in ("is", "are", "of"):
                return f"{said} and {also}"
        self.i = start
        return said

    def _one_scale(self) -> str:
        rest = " ".join(self.words[self.i:self.i + 14])
        found = self._SCALES.match(rest)
        if not found or rest[found.end():found.end() + 1] not in ("", " "):
            raise NotRead("proportional to")
        self.i += len(found[0].split())
        said = found[0].removeprefix("the ")
        if said.endswith("health") and self.take("of the caster"):
            said = "caster's " + said
            if self.take("and the foremost ally except for the caster"):
                said += " and that of the foremost ally"
        return said

    # Colour: how something looks, which says nothing about what it does

    def colour_end(self, people: bool = False) -> int:
        """How far words go on that do nothing. Raises if an effect is named among them.
        `people`: allies may be named too, as in "covers all allies with ..."."""
        n = self.i
        while n < self.end:
            word, after = self.words[n], self.words[n + 1] if n + 1 < self.end else ""
            if self.words[n:n + 4] == ["and", "takes", "a", "break"]:
                n += 4
                continue
            if word == "soul" and self.words[n - 1] == "their" or word == "skill" and (
                    self.words[n - 2] == "a" and after in ("and", ",", "")):
                n += 1
                continue
            if word in (",", "before", "when", "if", "after") or word == "to" and (
                    after in VERBS or after in ADVERBS or after == "fully") or (
                    word == "by" and after in EFFECTIVE):
                break
            if word == "and" and (after in VERBS and after not in _WEAPONS or after in ADVERBS
                                  or after in STARTS):
                break
            if word in ("with", "has", "a", "an") and (after.endswith("%") or after in (
                    "a", "an") and n + 2 < self.end and self.words[n + 2].endswith("%")):
                break
            if word == "dual" and after != "attack":
                n += 1
                continue
            if word == "each" and after == "to" or word == "per" or word in (
                    "dealing", "regardless", "proportional", "or"):
                break
            if (word in EFFECTIVE and not (people and word in ("ally", "allies"))) or (
                    word[0].isdigit() or word == "("):
                raise NotRead(word)
            n += 1
        return n

    # Conditions

    def condition(self) -> Condition | None:
        """The condition that begins here: up to the comma, or as far as the words make one."""
        start = self.i
        stop = next((n for n in range(start, self.end) if self.words[n] == ","), self.end)
        ends = [stop, *(n for n in range(stop - 1, start + 1, -1)
                        if VERBS.get(self.words[n], ("", ""))[1] in ("s", "ing")
                        or self.words[n] in ("before", "and", "or"))]
        for end in ends:
            if found := condition(" ".join(self.words[start:end])):
                self.i = end
                return found
        if start == 0 and stop < self.end:  # only before a comma, where it certainly ends
            if found := unknown(" ".join(self.words[start:stop])):
                self.i = stop
                return found
        return None

    def lead(self) -> bool:
        """A condition that stands before what happens, with its comma."""
        start = self.i
        if self.word() not in STARTS or (found := self.condition()) is None:
            return False
        if self.about.friend and not self.about.foe and "target" in self.words[start:self.i]:
            self.first = self.first or self.about.friend  # used on an ally: that is the target
        if self.drafts:  # a new condition for what follows; what set it all off stays
            if found.whens and not self.whens and self.state:
                self.state = ", ".join(filter(None, (self.state, found.state)))
            else:
                self.state = found.state
            self.whens = found.whens or self.whens
        else:
            if self.whens == (When.EVADES,) and found.whens == (When.ATTACKED,):
                found = found._replace(whens=())  # "when evading, at the moment of being attacked"
            if found.whens == (When.EVADES,):
                self.whens = ()  # "when attacked, if the caster successfully evades"
            if self.whens and found.whens and self.words[start - 1] != "and":
                raise NotRead("two triggers")
            self.whens += tuple(when for when in found.whens if when not in self.whens)
            self.state = ", ".join(filter(None, (self.state, found.state)))
        self.named = found.about or self.named
        if found.state == "for allies that are not dead":
            self.first = Who.ALLIES, ""
        self.take(",")
        if self.word() == "and" and self.word(1) in STARTS:
            self.i += 1
        elif self.at("and the caster") and "," in self.words[self.i:]:  # "if A, and B, ..."
            stop = self.words.index(",", self.i)
            also = condition(" ".join(("when", *self.words[self.i + 1:stop])))
            if also and not also.whens:
                self.state = ", ".join(filter(None, (self.state, also.state)))
                self.i = stop + 1
        return True
