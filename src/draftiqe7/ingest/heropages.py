"""Reads one hero page of gacha.gg: every skill as it is with all upgrades, before them, and
after the third awakening. In World Arena everybody is fully awakened with maxed skills (owner,
2026-12-25), so that last form is the one the advice has to read.

Only the reading; nothing here opens an address.
"""

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

_SLOT = re.compile(r"Skill (\d+)|Passive")  # some passives have no number
_COOLDOWN = re.compile(r"Cooldown (\d+) turns?(?: \((\d+) before enhancement\))?")
_SOULS = re.compile(r"gains (\d+) Souls?")
_COST = re.compile(r"(?:costs|consumes) (\d+) ([A-Z][A-Za-z ]+)")
_SOULBURN = re.compile(r"Soul Burn \((\d+) Souls?\):\s*(.*)", re.S)
_STEP = re.compile(r"\+\d+\s+(.+)")
_SKIPPED = {"script", "style", "svg"}


class PageError(ValueError):
    """The page is not what it was when this was written."""


@dataclass(frozen=True)
class Form:
    """What a skill says in one form."""

    description: str
    cooldown: int | None = None  # None: the page names none
    soulburn: str | None = None
    soulburn_cost: int | None = None


@dataclass(frozen=True)
class PageSkill:
    slot: int
    name: str
    maxed: Form  # with all upgrades
    basic: Form | None  # before them, where the text differs
    awakened: Form | None  # after the third awakening, where it improves this skill
    upgrades: tuple[str, ...]
    souls: int | None
    passive: bool = False  # True: the page calls it so; most passives are not marked

    @property
    def final(self) -> Form:
        return self.awakened or self.maxed


@dataclass(frozen=True)
class HeroPage:
    name: str
    skills: tuple[PageSkill, ...]


@dataclass
class _Skill:
    name: str = ""
    label: str = ""
    lines: dict[str, list[str]] = field(default_factory=lambda: {
        "head": [], "maxed": [], "basic": [], "awakened": []})
    steps: list[str] = field(default_factory=list)


class _Reader(HTMLParser):
    """Goes by the headings and paragraphs, not by the names of styles, which change."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skills: list[_Skill] = []
        self.names: list[str] = []
        self._inside = self._over = False  # in the section, and past it
        self._skip = 0
        self._text: list[str] | None = None
        self._part = "head"
        self._list = ""

    def handle_starttag(self, tag, attrs) -> None:
        if tag in _SKIPPED:
            self._skip += 1
        if tag in ("h1", "h2", "h3", "h4", "p", "summary") or tag == "li" and self._list:
            self._text = []
        elif tag in ("ol", "ul") and self._inside and self.skills and self.skills[-1].label:
            self._list = tag
        elif tag == "span" and self._inside and self.skills and not self.skills[-1].label:
            self._text = []

    def handle_data(self, data) -> None:
        if self._text is not None and not self._skip:
            self._text.append(data)

    def handle_endtag(self, tag) -> None:
        if tag in _SKIPPED:
            self._skip = max(0, self._skip - 1)
            return
        if tag in ("ol", "ul"):
            self._list = ""
        waits_for_label = tag == "span" and self.skills and not self.skills[-1].label
        if tag not in ("h1", "h2", "h3", "h4", "p", "summary", "li") and not waits_for_label:
            return
        if self._text is None:
            return
        text = re.sub(r"[ \t]+", " ", "".join(self._text)).strip()
        text = re.sub(r"\s+([.,])", r"\1", text)
        self._text = None
        if tag == "h1":
            self.names.append(text)
        elif tag == "h2":
            self._over = self._over or self._inside
            self._inside = text == "Skills" and not self._over
        elif not self._inside:
            return
        elif tag == "h3":
            self.skills.append(_Skill(text))
            self._part = "head"
        elif not self.skills:
            return
        elif waits_for_label:
            if _SLOT.fullmatch(text):
                self.skills[-1].label = text
        elif tag == "summary" and text == "Before enhancement":
            self._part = "basic"
        elif tag == "h4" and re.sub(r"\s+", " ", text) == "After awakening stage 3":
            self._part = "awakened"
        elif tag == "li":
            if self._list == "ol" and (step := _STEP.fullmatch(text)):
                self.skills[-1].steps.append(step[1])
        elif tag == "p":
            head = self._part == "head" and (_COOLDOWN.match(text) or _SOULS.match(text)
                                             or _COST.match(text))
            if self._part == "head" and not head:
                self._part = "maxed"
            self.skills[-1].lines[self._part].append(text)


def _form(lines: list[str], cooldown: int | None) -> Form | None:
    soulburn = cost = None
    said = []
    for line in lines:
        if match := _SOULBURN.fullmatch(line):
            cost, soulburn = int(match[1]), match[2].strip()
        elif match := _COOLDOWN.match(line):
            cooldown = int(match[1])
        elif line:
            said.append(line)
    return Form("\n".join(said), cooldown, soulburn, cost) if said else None


def read_page(html: str) -> HeroPage:
    """Everything a page says about the three skills. PageError: it has another form."""
    reader = _Reader()
    reader.feed(html)
    if len(reader.names) != 1 or not reader.names[0]:
        raise PageError(f"The page has {len(reader.names)} titles instead of one hero's name")
    skills = []
    for place, raw in enumerate(reader.skills, 1):
        passive = raw.label == "Passive"
        slot = place if passive else int(raw.label.split()[1]) if raw.label else 0
        if slot not in (1, 2, 3):
            continue  # a fourth one repeats the skill of a second form
        head = " ".join(raw.lines["head"])
        turns = _COOLDOWN.search(head)
        now = int(turns[1]) if turns else None
        before = int(turns[2]) if turns and turns[2] else now
        maxed = _form(raw.lines["maxed"], now)
        if maxed is None:
            raise PageError(f"Skill {slot} has no text")
        souls = _SOULS.search(head)
        skills.append(PageSkill(
            slot, raw.name, maxed, _form(raw.lines["basic"], before),
            _form(raw.lines["awakened"], now), tuple(raw.steps),
            int(souls[1]) if souls else None, passive))
    if [skill.slot for skill in skills] != [1, 2, 3]:
        raise PageError(f"The page has the skills {[skill.slot for skill in skills]}")
    return HeroPage(reader.names[0], tuple(skills))
