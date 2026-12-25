"""Reads the skills of a hero into facts. Never a guess: see docs/skills.md."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from draftiqe7.models.hero import Hero, Skill
from draftiqe7.skills.conditions import condition
from draftiqe7.skills.cursor import Context, Draft, NotRead, tokens
from draftiqe7.skills.model import Fact, Reading, Unread, What, When, Who
from draftiqe7.skills.phrases import limit
from draftiqe7.skills.sentence import Sentence
from draftiqe7.skills.words import BUFFS, DEBUFFS, RESOURCES, STATS

_HEAD = re.compile(  # "Shuffle: ...", "Blink (gains 10 Soul): ..."
    r"(?:^|(?<=[.!)\n])\s*|(?<=\n))([A-Z][^.:\n()]{1,48}?)\s*(\([^()]{3,40}\))?\s*:(?=\s)")
_CALLED = re.compile(
    r"\b(?:[Aa]ctivat(?:es?|ing)|uses?|instead of|with) "
    r"((?:[A-Z][\w'\-]*[!?]?)(?::? (?:of |the |and |to )*(?!Attacks|Grants|Increases)"
    r"[A-Z][\w'\-]*[!?]?)*)")
_MISSPELT = (("lncinerate", "Incinerate"),
             ("extra attack, counterattack, or", "extra attack or counterattack or"),
             ("arandom", "a random"), ("casterfor", "caster for"),
             ("anddecreased", "and decreased"),
             ("Readiness the caster", "Readiness of the caster"))
# Other ways to write the same: "30.0%", "(Greater)to", and a target with its condition behind it.
_REWRITTEN = ((re.compile(r"(\d)\.0(?=%)"), r"\1"), (re.compile(r"\)(?=[a-z])"), ") "),
              (re.compile(r"\bagainst a target (?=inflicted with )"), "when the target is "),
              # What the two do then follows in sentences of its own.
              (re.compile(r"\b[A-Z][a-z]+ and [A-Z][a-z]+ launch a coordinated attack\."), ""),
              (re.compile(r"\bBy restoring balance[^,.]*, "), ""),
              (re.compile(r", which enhances (?=[A-Z])[\w' ]+(?=\.)"), ""))
_NO_SKILLS = {*STATS, *RESOURCES, *BUFFS, *DEBUFFS, "soulburn", "dual attack"}
_ENDS = re.compile(r"(?<=\.)\s+|(?<=!)\s+(?=[^a-z\s])|\n+")
_EXPLAINED = re.compile(r"([A-Z][\w'! ]{2,40}?) \((?:Undispellable|Dispellable)\) - ")


@dataclass
class _Part:
    """The skill itself, or a follow-up skill described in its text."""

    name: str
    form: str = ""  # of a hero with two of them
    drafts: list[tuple[Draft, str]] = field(default_factory=list)


def read(hero: Hero) -> Reading:
    """Everything the skills of a hero do, as far as the app can read it."""
    facts: list[Fact] = []
    unread: list[Unread] = []
    count, missing = 0, []
    names = {name for skill in hero.skills or () if (name := getattr(skill, "name", None))}
    for skill in hero.skills or ():
        if not skill.description:
            missing.append(skill.slot)
            continue
        found, left, many = _skill(skill, names)
        facts += found
        unread += left
        count += many
    return Reading(tuple(facts), tuple(unread), count, tuple(missing))


_KEPT: dict[int, tuple[Hero, Reading]] = {}


def reading(hero: Hero) -> Reading:
    """What was read from a hero, each hero only once. Many ask for it, in every step."""
    kept = _KEPT.get(id(hero))
    if kept is None:
        if len(_KEPT) > 2000:  # more than there are heroes: data that was replaced
            _KEPT.clear()
        kept = _KEPT[id(hero)] = hero, read(hero)  # held, so that its id stays its own
    return kept[1]


def facts(hero: Hero) -> tuple[Fact, ...]:
    return reading(hero).facts


class _Names:
    """Names of skills become one word each, so that nothing in them is taken for an effect."""

    def __init__(self, text: str, known: set[str]) -> None:
        text = re.sub(r"(\d),(\d{3})", r"\1\2", re.sub("[’‘]", "'", text).replace("§", ""))
        for pattern, same in _REWRITTEN:
            text = pattern.sub(same, text)
        for wrong, right in _MISSPELT:
            text = text.replace(wrong, right)
        found = {match[1].strip() for match in _HEAD.finditer(text)}
        found |= {match[1] for match in _CALLED.finditer(text)}
        heads = {match[1].strip() for match in _HEAD.finditer(text)}
        found = heads | {name for name in found if name.casefold() not in _NO_SKILLS}
        known = {name for name in known if name.casefold() not in _NO_SKILLS}
        self.names = sorted({*found, *(name.replace("’", "'") for name in known)},
                            key=lambda name: (-len(name), name))
        for n, name in enumerate(self.names):
            text = re.sub(rf"(?<![\w§]){re.escape(name)}(?![\w'])", f"§{n}", text)
        # A follow-up skill described right where it is named gets a sentence of its own.
        self.text = re.sub(r"(activating )(§\d+)\s*:", r"\1\2. \2:", text)

    def back(self, text: str) -> str:
        return re.sub(r"§(\d+)", lambda match: self.names[int(match[1])], text)


def _skill(skill: Skill, known: set[str]) -> tuple[list[Fact], list[Unread], int]:
    names = _Names(skill.description or "", known)
    parts, unread, count = [_Part("")], [], 0
    about = Context()
    for sentence in _sentences(names.text):
        count += 1
        if head := re.match(r"(§\d+)\s*(?:\(([^()]*)\))?\s*:\s*", sentence):
            parts.append(_Part(names.back(head[1])))
            about = Context(about.foe)
            if head[2]:
                sentence = f"[{head[2]}] {sentence[head.end():]}"
            else:
                sentence = sentence[head.end():]
            if not sentence:
                continue
        if form := re.match(r"\(([^()]+)\)\s+(?=\S)", sentence):  # a hero with two forms
            parts.append(_Part("", names.back(form[1])))
            about = Context()
            sentence = sentence[form.end():]
        quote = names.back(sentence)
        given = None  # "Sample Might (Undispellable) - Increases Speed by 20%."
        if explained := _EXPLAINED.match(sentence):
            given = next((one for part in parts for one, _ in part.drafts if one.what is What.BUFF
                          and one.thing.casefold() == explained[1].casefold()), None)
            if given is None:
                unread.append(Unread(skill.slot, quote))
                continue
            sentence = sentence[explained.end():]
        plain = sentence.rstrip(". ,").strip()
        if said := limit(" ".join(tokens(plain))):
            if _limited(parts, *said):
                continue
            unread.append(Unread(skill.slot, quote))
            continue
        # "The effect can only be activated once per turn, and ..."
        cut = plain.rfind(", and ")
        if cut > 0 and (said := limit(" ".join(tokens(plain[:cut])))) and _limited(parts, *said):
            plain = plain[cut + 6:]
        extra = []
        if gain := re.match(r"\[[^\]]*\]\s*", plain):
            extra, plain = [gain[0]], plain[gain.end():]
        try:
            drafts = [draft for text in (*extra, plain) if text
                      for draft in Sentence(text, about).read()]
        except NotRead:
            unread.append(Unread(skill.slot, quote))
            continue
        if given:  # it holds for whoever has it, as long as it lasts
            for one in drafts:
                one.who, one.whom, one.whens, one.turns = (
                    given.who, given.whom, given.whens, given.turns)
                one.if_ = ", ".join(filter(None, (one.if_, f"with {given.thing}")))
            parts[-1].drafts += [(draft, quote) for draft in drafts]
            continue
        parts[-1].drafts += [(draft, quote) for draft in drafts]
        about.drafts = drafts
        about.friend = next(((Who.ALLY, "") for one in drafts if one.helps and one.who in (
            Who.ALLY, Who.OTHER_ALLY, Who.DEAD_ALLY)), about.friend)
        about.foe = next((
            (one.who, one.whom) for one in drafts if one.what is What.ATTACK), about.foe)
    if passive := _is_passive(skill):
        _standing(parts)
    found = list(_facts(skill, parts, names, " ".join(one.quote for one in unread)))
    if not passive and found and not unread and _is_said_to_hit(skill, found):
        foe = next((fact.who for fact in found if fact.who.hostile), Who.ENEMY)
        found.insert(0, Fact(skill.slot, What.ATTACK, foe, found[0].quote))
    return found, unread, count


def _is_said_to_hit(skill: Skill, found: list[Fact]) -> bool:
    """ "Slashes with a sword" names no enemy. That it is an attack is known only because the
    skill is enhanced by "+5% damage dealt"."""
    return not any(fact.what in (What.ATTACK, What.EXTRA_DAMAGE) for fact in found) and any(
        "damage dealt" in line.casefold() for line in getattr(skill, "enhancements", None) or ()
        if line)


def _sentences(text: str) -> list[str]:
    """The sentences of a text. A condition with a full stop of its own belongs to the one
    before it: "Increases ... by 20%. When the enemy uses a non-attack skill."."""
    found: list[str] = []
    for sentence in filter(None, map(str.strip, _ENDS.split(text))):
        if found and sentence.startswith(("When", "After")) and "," not in sentence and condition(
                " ".join(tokens(sentence.rstrip(".")))):
            found[-1] = f"{found[-1].rstrip('.')} {sentence[0].lower()}{sentence[1:]}"
        else:
            found.append(sentence)
    return found


def _is_passive(skill: Skill) -> bool:
    """The data does not mark all of them. A skill nobody can use has no cooldown to name, and
    its text begins with what it waits for or with what it raises."""
    if (marked := getattr(skill, "passive", None)) is not None:
        return marked
    if getattr(skill, "form", None) and skill.cooldown:
        return False  # the hero pages name turns of active skills only
    return bool(re.match(r"(?:when|after(?: (?:being|attacking|using|suffering)\b| (?!\w+ing\b))|"
                         r"at the (?:start|end|moment)|upon|every time|immune)\b|"
                         r"increases (?!combat readiness)[\w ]+? by \d+%|"
                         r"grants \d+% (?:additional )?damage (?:share|reduction)", (skill.description or "").casefold()))


def _standing(parts: list[_Part]) -> None:
    """In a passive skill nothing is "used": what names no trigger holds all the time, and "an
    additional 10%" comes with whatever the sentence before it waits for."""
    before: tuple[When, ...] = ()
    same: dict[tuple[What, str], tuple[When, ...]] = {}  # what has been set off how
    for draft, quote in ((d, q) for part in parts if not part.name for d, q in part.drafts):
        if draft.whens:
            before = same[draft.what, draft.thing] = draft.whens
        elif draft.what is What.REPLACE:
            draft.whens = (When.USE,)
        elif draft.if_.startswith("if the attack hits"):
            draft.whens = (When.ATTACKS,)
        elif draft.if_.endswith("at the end of the turn"):
            draft.whens, draft.if_ = (When.TURN_END,), draft.if_.removesuffix(
                "at the end of the turn").rstrip(", ")
        elif before and draft.what in (What.GROWS, What.CHANGE):
            draft.whens = before
        elif draft.if_ and "additional" in quote and (draft.what, draft.thing) in same:
            draft.whens = same[draft.what, draft.thing]
        else:
            draft.whens = (When.ALWAYS,)


# "The Barrier effect can only be activated once per turn": which facts are meant.
_MEANT = (
    (r"barrier", lambda one, quote: one.what is What.BARRIER),
    (r"immortality", lambda one, quote: "Immortality" in one.thing),
    (r"a random buff", lambda one, quote: one.thing == "Random Buff"),
    (r"combat readiness increase", lambda one, quote: one.what is What.PUSH),
    (r"dispelling debuffs?|debuff dispelling", lambda one, quote: one.what is What.CLEANSE),
    (r"after attacking", lambda one, quote: When.ATTACKS in one.whens),
    # "When attacked" may be another effect of the same skill.
    (r"after being attacked", lambda one, quote: When.ATTACKED in one.whens
     and "after being attacked" in quote.casefold()),
    (r"upon an enemy's revival", lambda one, quote: When.ENEMY_REVIVES in one.whens),
    (r"following an enemy's extra turn", lambda one, quote: When.ENEMY_EXTRA_TURN in one.whens),
    (r"at the start of the turn", lambda one, quote: When.TURN_START in one.whens),
    (r"upon enemy death", lambda one, quote: When.ENEMY_DIES in one.whens),
    (r"each", lambda one, quote: bool(one.whens)))


def _limited(parts: list[_Part], what: str, often: str) -> bool:
    """Notes how often something can happen at the facts it is about. False: nothing fits."""
    what = re.sub(r"\b(?:effects?|this|these)\b", "", what).strip()
    what = re.sub(r"\s+", " ", what.removeprefix("the ")).strip()
    everything = [entry for part in parts for entry in part.drafts]
    if what in ("", "the"):
        found = _last(parts)
    else:
        found = []
        for one in what.split(" and "):
            if one.startswith("§"):
                here = [draft for draft, _ in everything if draft.thing == one]
            elif named := [draft for draft, _ in everything if draft.what is What.BUFF
                           and draft.thing.casefold() == one]:
                here = named
            else:
                here = next(([draft for draft, quote in everything if fits(draft, quote)]
                             for pattern, fits in _MEANT if re.fullmatch(pattern, one.strip())),
                            [])
            if not here:
                return False
            found += here
    for draft in found:
        draft.limit = often
    return bool(found)


def _last(parts: list[_Part]) -> list[Draft]:
    """What the sentence before says."""
    for part in reversed(parts):
        if part.drafts:
            quote = part.drafts[-1][1]
            return [draft for draft, said in part.drafts if said == quote]
    return []


_UNKNOWN_START = "by something the app does not understand"
_WHILE_READY = re.compile(r"\bavailable according to|\b(?:is|is not) on cooldown\b")
_HOLDS = (What.IMMUNE, What.FORBIDS, What.DAMAGE_CAP, What.DAMAGE_SHARE)
_CAN_HOLD = (What.LESS_DAMAGE, What.STAT_UP, What.STAT_DOWN)
_SAYS_MORE = (Who.ALLY_BY_STAT, Who.ENEMY_BY_STAT, Who.SOME_ALLIES, Who.SOME_ENEMIES)


def _facts(skill: Skill, parts: list[_Part], names: _Names, unread: str) -> Iterator[Fact]:
    starters: dict[str, list[Draft]] = {}  # by the follow-up skill they set off
    for part in parts:
        for draft, _ in part.drafts:
            if draft.what in (What.ACTIVATE, What.REPLACE, What.COUNTERATTACK) and draft.thing:
                starters.setdefault(names.back(draft.thing), []).append(draft)
    for part in parts:
        if part.name and part.name not in starters and part.name in unread:
            for draft, _ in part.drafts:  # what sets it off stands in what was not read
                draft.whens = (When.OTHER,)
                draft.if_ = ", ".join(filter(None, (_UNKNOWN_START, draft.if_)))
        for draft, quote in part.drafts:
            for when, more, often in _set_off(draft, starters.get(part.name, ())):
                yield Fact(
                    skill.slot, draft.what, draft.who or Who.SELF, quote, when,
                    names.back(draft.thing), draft.amount, draft.most, draft.percent, draft.turns,
                    draft.chance, draft.times, draft.grows,
                    names.back(", ".join(filter(None, (
                        part.form and f"as {part.form}", more,
                        # Of several triggers only the unusual one keeps its words.
                        draft.if_ if When.OTHER not in draft.whens or when is When.OTHER
                        else "")))),
                    draft.limit or often,
                    draft.whom if draft.who in _SAYS_MORE or draft.whom[:1].isupper() else "",
                    part.name)


def _set_off(draft: Draft, by: Iterable[Draft]) -> Iterator[tuple[When, str, str]]:
    """When something happens: a follow-up skill comes when it is set off, and so does all that
    it does."""
    if not by:
        for when in draft.whens or (
                (When.ALWAYS,) if draft.what in _HOLDS or draft.what in _CAN_HOLD and (
                    # "all Heroes" for no number of turns is a rule of the whole battle
                    draft.who is Who.EVERYBODY and not draft.turns
                    or _WHILE_READY.search(draft.if_)) else (When.USE,)):
            yield when, "", ""
        return
    for start in by:
        chance = f"with a {start.chance}% chance" if (start.chance or 100) < 100 else ""
        for when in start.whens or (When.USE,):
            said = ", ".join(filter(None, (start.if_, chance)))
            # It may wait for something of its own as well.
            if draft.whens and draft.whens != (When.USE,):
                for own in draft.whens:
                    yield own, ", ".join(filter(None, (
                        "" if when is When.USE else when.value, said))), start.limit
            else:
                yield when, said, start.limit
