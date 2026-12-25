"""Reads the skills of a hero into facts. Never a guess: see docs/skills.md."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace

from draftiqe7.models.hero import Hero, Skill
from draftiqe7.skills.actions import Sentence
from draftiqe7.skills.cursor import Context, Draft, NotRead, tokens
from draftiqe7.skills.model import Fact, Reading, Unread, What, When, Who
from draftiqe7.skills.phrases import limit
from draftiqe7.skills.words import BUFFS, DEBUFFS, RESOURCES, STATS

_HEAD = re.compile(  # "Shuffle: ...", "Blink (gains 10 Soul): ..."
    r"(?:^|(?<=[.!)\n])\s*|(?<=\n))([A-Z][^.:\n()]{1,48}?)\s*(\([^()]{3,40}\))?\s*:(?=\s)")
_CALLED = re.compile(
    r"\b(?:[Aa]ctivat(?:es?|ing)|uses?|instead of|with) "
    r"((?:[A-Z][\w'\-]*[!?]?)(?::? (?:of |the |and |to )*[A-Z][\w'\-]*[!?]?)*)")
_MISSPELT = (("lncinerate", "Incinerate"),
             ("extra attack, counterattack, or", "extra attack or counterattack or"))
_NO_SKILLS = {*STATS, *RESOURCES, *BUFFS, *DEBUFFS, "soulburn", "dual attack"}
_ENDS = re.compile(r"(?<=[.!])\s+|\n+")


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
    names = {skill.name for skill in hero.skills or () if skill.name}
    for skill in hero.skills or ():
        if not skill.description:
            missing.append(skill.slot)
            continue
        found, left, many = _skill(skill, names)
        facts += found
        unread += left
        count += many
    return Reading(tuple(facts), tuple(unread), count, tuple(missing))


class _Names:
    """Names of skills become one word each, so that nothing in them is taken for an effect."""

    def __init__(self, text: str, known: set[str]) -> None:
        text = re.sub(r"(\d),(\d{3})", r"\1\2", text.replace("’", "'"))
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
        self.text = text

    def back(self, text: str) -> str:
        return re.sub(r"§(\d+)", lambda match: self.names[int(match[1])], text)


def _skill(skill: Skill, known: set[str]) -> tuple[list[Fact], list[Unread], int]:
    names = _Names(skill.description or "", known)
    parts, unread, count = [_Part("")], [], 0
    about = Context()
    for sentence in filter(None, map(str.strip, _ENDS.split(names.text))):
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
        parts[-1].drafts += [(draft, quote) for draft in drafts]
        about.drafts = drafts
        about.foe = next((
            (one.who, one.whom) for one in drafts if one.what is What.ATTACK), about.foe)
    return list(_facts(skill, parts, names)), unread, count


# "The Barrier effect can only be activated once per turn": which facts are meant.
_MEANT = (
    (r"barrier", lambda one: one.what is What.BARRIER),
    (r"immortality", lambda one: "Immortality" in one.thing),
    (r"a random buff", lambda one: one.thing == "Random Buff"),
    (r"combat readiness increase", lambda one: one.what is What.PUSH),
    (r"dispelling debuffs?|(?:the )?debuff dispelling", lambda one: one.what is What.CLEANSE),
    (r"(?:the )?(?:after attacking)", lambda one: When.ATTACKS in one.whens),
    (r"(?:the )?(?:after being attacked)", lambda one: When.ATTACKED in one.whens),
    (r"(?:the )?(?:upon an enemy's revival)", lambda one: When.ENEMY_REVIVES in one.whens),
    (r"(?:the )?(?:following an enemy's extra turn)",
     lambda one: When.ENEMY_EXTRA_TURN in one.whens),
    (r"(?:the )?(?:at the start of the turn)", lambda one: When.TURN_START in one.whens),
    (r"(?:the )?(?:upon enemy death)", lambda one: When.ENEMY_DIES in one.whens),
    (r"each", lambda one: bool(one.whens)))


def _limited(parts: list[_Part], what: str, often: str) -> bool:
    """Notes how often something can happen at the facts it is about. False: nothing fits."""
    what = re.sub(r"\b(?:effects?|this|these)\b", "", what).strip()
    everything = [draft for part in parts for draft, _ in part.drafts]
    if what in ("", "the"):
        found = _last(parts)
    else:
        found = []
        for one in what.split(" and "):
            if one.startswith("§"):
                here = [draft for draft in everything if draft.thing == one]
            else:
                here = next(([draft for draft in everything if fits(draft)]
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


def _facts(skill: Skill, parts: list[_Part], names: _Names) -> Iterator[Fact]:
    for part in parts:
        for draft, quote in part.drafts:
            for when in draft.whens or (When.USE,):
                yield Fact(
                    skill.slot, draft.what, draft.who or Who.SELF, quote, when,
                    names.back(draft.thing), draft.amount, draft.most, draft.percent, draft.turns,
                    draft.chance, draft.times, draft.grows,
                    ", ".join(filter(None, (part.form and f"as {part.form}",
                                            names.back(draft.if_)))), draft.limit,
                    draft.whom, part.name)


_ = replace
