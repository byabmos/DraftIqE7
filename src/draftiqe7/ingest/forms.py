"""Puts the texts of the hero pages into the joined data: every skill as it is in World Arena.

There everybody brings heroes fully awakened with all skills enhanced. So the form with all
upgrades, and after the third awakening where that improves the skill, becomes the text that the
app reads. The forms before stay beside it, for whoever wants to see what changes. A hero whose
page is not here yet keeps what it had.
"""

import re
from collections.abc import Mapping

from draftiqe7.ingest.adapters import key
from draftiqe7.ingest.heropages import Form, HeroPage, PageSkill
from draftiqe7.ingest.patches import likeness
from draftiqe7.ingest.texts import EffectFinder
from draftiqe7.models.hero import AWAKENED, MAXED

SOURCE = {
    "id": "gachagg", "name": "gacha.gg (hero pages)",
    "attribution": "Skill texts with all upgrades and after the third awakening: gacha.gg.",
    "url": "https://www.gacha.gg/epic-seven/characters",
    "permission": "Public pages, robots.txt allows them, no restriction on this use is named; that "
                  "is no permission. Stops if they object. Private use only; not to be published.",
}
SAME_SKILL = 0.5  # as alike as this, the older text is about the same skill and not a rework

# "Sample Wave can only be activated once every 3 turns." The pages leave such limits out.
_LIMIT = re.compile(r"(can (?:only be|be only|be) (?:activated|triggered|granted) once "
                    r"(?:every \d+ turns?|per turn|per battle))\b", re.IGNORECASE)
_ENDS = re.compile(r"(?<=[.!])[ ]+(?=[A-Z])|\n+")
_MORE = re.compile(r"\s+(?:takes priority|is activated|and)\b.*|,.*", re.DOTALL)


def join(dataset: dict, pages: Mapping[str, HeroPage]) -> int:
    """Change the joined data in place; `pages` by hero ID. How many heroes were on a page."""
    if not pages:
        return 0
    effects = {key(item["name"]): item["id"] for item in dataset.get("effects") or ()}
    finder = EffectFinder([item["name"] for item in dataset.get("effects") or ()])
    done = 0
    for hero in dataset["heroes"]:
        page = pages.get(hero["id"])
        if page is None or not fits(page, hero):
            continue
        old = {skill["slot"]: skill for skill in hero.get("skills") or ()}
        kept: list[int] = []
        hero["skills"] = [_skill(skill, old.get(skill.slot), finder, effects, kept)
                          for skill in page.skills]
        hero["skills"] += [skill for slot, skill in old.items()
                           if slot not in {one.slot for one in page.skills}]
        hero["notes"] = [note for note in hero.get("notes") or ()
                         if not re.match(r"Skill [\d, ]+: |Skill values are |Only the skill texts",
                                         note)]
        if kept:
            hero["notes"].append(f"Skill {', '.join(map(str, kept))}: how often it can happen is "
                                 "from the older text; the hero page leaves it out.")
        hero.setdefault("provenance", {}).setdefault("skills", SOURCE["id"])
        done += 1
    if done:
        dataset["sources"].append(SOURCE | {"retrieved": dataset["updated"]})
    return done


def fits(page: HeroPage, hero: dict) -> bool:
    """Whether the page is about this hero."""
    return key(page.name) == key(hero["name"])


def _skill(page: PageSkill, old: dict | None, finder: EffectFinder, effects: dict[str, str],
           kept: list[int]) -> dict:
    final, entry = page.final, dict(old or {"slot": page.slot, "name": page.name or None})
    before = entry.get("description") or ""
    same = bool(before) and max(likeness(before, page.maxed.description),
                                likeness(before, final.description)) >= SAME_SKILL
    description = _with_limits(final.description, before) if same else final.description
    if description != final.description:
        kept.append(page.slot)
    entry["name"] = entry.get("name") or page.name or None
    if before and not same:  # a rework: its new name counts, and what else was known may not hold
        entry["name"] = page.name or entry["name"]
        entry.pop("passive", None)
    entry["description"] = description
    if page.passive:
        entry["passive"] = True
    entry["form"] = AWAKENED if page.awakened else MAXED
    for name, form in (("maxed", page.maxed if page.awakened else None), ("basic", page.basic)):
        entry.pop(name, None)
        if form is not None and form.description != final.description:
            entry[name] = form.description
    # Turns between two uses. The pages name none for skills that have none.
    if final.cooldown is not None:
        entry["cooldown"] = final.cooldown
    else:
        if entry.get("cooldown"):  # of a passive: how often it works, which its text says
            entry["cooldown"] = 0
        if page.slot > 1 and entry.get("passive") is False:  # active skills have turns, but for
            del entry["passive"]  # those that cost something else: the text has to tell
    entry.pop("soulburn", None)
    if burnt := final if final.soulburn else page.maxed if page.maxed.soulburn else None:
        entry["soulburn"] = _soulburn(burnt)
    if entry.get("enhancements") is None and page.upgrades:
        entry["enhancements"] = list(page.upgrades)
    entry["effects"] = list(dict.fromkeys(
        effects[key(name)] for name in finder.find(entry["description"])))
    entry["source"] = SOURCE["id"]
    return {name: value for name, value in entry.items() if value is not None or name == "name"}


def _soulburn(form: Form) -> str:
    return form.soulburn + (f" (-{form.soulburn_cost} souls)" if form.soulburn_cost else "")


def _with_limits(page: str, older: str) -> str:
    """The page's text with how often something can happen, from the older one, if the page
    says nothing of that. It goes behind the sentence it followed there: which effect it is
    about depends on that. Where that sentence is not found, it is left out."""
    if _LIMIT.search(page):
        return page
    said, theirs = _sentences(older), _sentences(page)
    for place, sentence in reversed(list(enumerate(said))):
        if not (match := _LIMIT.search(sentence)):
            continue
        start = sentence[:match.start()].strip()
        who = _MORE.sub("", start)
        # What it says besides the limit is in the page, and says best where that is.
        about = start if who != start else said[place - 1] if place else ""
        at, best = max(((n, likeness(about, one)) for n, one in enumerate(theirs)),
                       key=lambda found: found[1], default=(0, 0.0))
        if best < SAME_SKILL:
            continue
        often = re.sub("can be only", "can only be", match[1], flags=re.IGNORECASE)
        theirs.insert(at + 1, (f"{who} {often}" if who else often[:1].upper() + often[1:])
                      + ".")
    return _joined(page, theirs)


def _sentences(text: str) -> list[str]:
    return [part for part in _ENDS.split(text) if part.strip()]


def _joined(page: str, sentences: list[str]) -> str:
    """With the page's own lines, since a new line begins a follow-up skill."""
    lines = {_sentences(line)[0] for line in page.split("\n") if line.strip()}
    text = ""
    for sentence in sentences:
        text += ("" if not text else "\n" if sentence in lines else " ") + sentence
    return text
