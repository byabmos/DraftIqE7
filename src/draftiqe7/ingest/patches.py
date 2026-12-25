"""Puts the balance notices over the joined data, so that skill texts are current.

The sources of skill texts read a hero once and then keep it, so their texts fall behind
with every patch. A notice says what a text was and what it became. Ours often words the
same thing a little differently, so it is judged by what the patch changed: a text that
still says what was taken away, and nothing of what was added, is the old one and gets the
"After". A text that says what was added is kept. Anything else is left as it is and marked
for the player to check: a text is never guessed.
"""

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from draftiqe7.ingest.adapters import key
from draftiqe7.ingest.notices import Notice, Row
from draftiqe7.ingest.sources import E7BARON, STEAMNEWS
from draftiqe7.ingest.texts import EffectFinder, stem
from draftiqe7.models.hero import AWAKENED, HeroCatalog

SOURCES = {entry["id"]: entry for entry in (STEAMNEWS, E7BARON)}
CLEAR = 0.5  # how much more of the old than of the new wording a text must hold, or the reverse
MOSTLY, HARDLY = 0.8, 0.2  # the same where the patch only added, or only took away
ALIKE = 0.5  # and, where it only added, this much of the whole text must be the old one
NEAR_EQUIPMENT = 0.75  # equipment texts are worded in another order
_SMALL = frozenset(("the", "a", "an", "of", "to", "and", "is", "are", "be", "it", "its"))
MAX_NOTE = 1500
_SUFFIX = re.compile(r"\s*\((Awakened|Soulburn|Skill Enhance(?:ment)?)\)$", re.IGNORECASE)
_COOLDOWN = re.compile(r"cooldown:\s*(\d+)", re.IGNORECASE)
_COST = re.compile(r"\(\s*(?:consume\s+|-)\s*(\d+)\s+souls?\s*\)", re.IGNORECASE)


@dataclass
class PatchReport:
    applied_through: str | None = None  # day of the newest notice used
    updated: list[str] = field(default_factory=list)  # replaced by the notice's text
    current: list[str] = field(default_factory=list)  # already said what the notice says
    check: list[str] = field(default_factory=list)  # changed, and ours is neither
    unknown: list[str] = field(default_factory=list)  # nothing here to apply it to


def tokens(text: str) -> list[str]:
    """Words and numbers, so that spaces, punctuation and ways of writing numbers count
    for nothing: "50.0% (max 100.0%)" and "50-100%" are the same. Footnotes and the cost
    in brackets that a notice adds to a skill are not part of its description."""
    text = re.sub(r"^\s*(\*.*|\[(?:Acquire|Gain|Consume)[^\]\n]*\])\s*$", "", text,
                  flags=re.MULTILINE | re.IGNORECASE)
    text = text.casefold().replace("’", "'").replace("'s", "")
    number = r"(\d+(?:\.\d+)?)%?"
    text = re.sub(rf"{number}\s*\(max\.?\s*{number}\)", r"\1 \2", text)
    text = re.sub(rf"{number}\s*[-–~]\s*{number}", r"\1 \2", text)
    found = re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", text.replace(",000", "000"))
    return [f"{float(word):g}" if word[0].isdigit() else word
            for word in found if word not in ("a", "an", "the")]


def same(a: str, b: str) -> bool:
    return tokens(a) == tokens(b)


def _bag(text: str) -> Counter:
    return Counter(stem(word) for word in tokens(text) if word not in _SMALL)


def _alike(a: Counter, b: Counter) -> float:
    return (a & b).total() / max((a | b).total(), 1)


def likeness(a: str, b: str) -> float:
    """How much of their words two texts share, from 0 to 1."""
    return _alike(_bag(a), _bag(b))


def leaning(have: str, row: Row) -> str | None:
    """Whether a text reads as before this change ("old") or after it ("new")."""
    ours, before, after = _bag(have), _bag(row.before), _bag(row.after)
    removed, added = before - after, after - before
    if not (removed or added) or not ours:
        return None
    # How much of what the change took away, and of what it added, ours holds.
    old = ((ours - after) & removed).total() / max(removed.total(), 1)
    new = ((ours - before) & added).total() / max(added.total(), 1)
    if removed and added:
        return "old" if old - new >= CLEAR else "new" if new - old >= CLEAR else None
    if added:
        if new >= MOSTLY:
            return "new"
        return "old" if new <= HARDLY and _alike(ours, before) >= ALIKE else None
    return "old" if old >= MOSTLY else "new" if old <= HARDLY else None


def standing(have: str, chain: list[tuple[Notice, Row]]) -> str:
    """"current", "old" (the newest "After" may replace it) or "unsure".

    A change that left the words as they were says nothing and needs no checking.
    """
    changed = [row for _, row in chain if not same(row.before, row.after)]
    if not changed or same(have, chain[-1][1].after):
        return "current"
    newest = changed[-1]
    if same(have, newest.before):
        return "old"
    if (lean := leaning(have, newest)) is not None:
        return "old" if lean == "old" else "current"
    for row in changed[:-1]:  # a text that stopped at an earlier step of the same chain
        if same(have, row.before) or same(have, row.after) or leaning(have, row):
            return "old"
    return "unsure"


def _kind(label: str) -> tuple[str, str]:
    """What a row changes, and the skill's name without the mark of its form."""
    name, marks = label.strip(), []
    while found := _SUFFIX.search(name):
        marks.append(found[1].casefold())
        name = name[:found.start()]
    if name.startswith("Exclusive Equipment"):
        return "equipment", name
    if name.startswith("Imprint"):
        return "imprint", name
    if name == "Constellation":
        return "zodiac", name
    if name.startswith("Effect"):
        return "effect", name
    if name.endswith(" Rune"):
        return "rune", name
    if "soulburn" in marks:
        return "soulburn", name
    if any(mark.startswith("skill enhance") for mark in marks):
        return "enhancements", name
    return ("awakened" if marks else "skill"), name


def _short(text: str) -> str:
    return text if len(text) <= MAX_NOTE else text[:MAX_NOTE - 3] + "..."


class _Hero:
    """One hero's changes, in order of date."""

    def __init__(self, hero: dict, equipment: dict | None, finder: EffectFinder,
                 effects: dict[str, str], report: PatchReport, read: date | None = None
                 ) -> None:
        """`read`: the day the hero's page was read, if its skills are from there."""
        self.hero, self.equipment, self.read = hero, equipment, read
        self.finder, self.effects, self.report = finder, effects, report
        self.from_notice: dict[date, set[int]] = {}  # day: slots that got its text
        self.runes: dict[date, list[str]] = {}  # day: skill tree bonuses that changed
        self.notes: list[str] = []

    def apply(self, rows: list[tuple[Notice, Row]]) -> None:
        skills = self.hero.get("skills") or []
        chains: dict[tuple[int, str], list[tuple[Notice, Row]]] = {}
        names = {key(skill["name"]): skill["slot"] for skill in skills if skill.get("name")}
        for notice, row in rows:
            kind, name = _kind(row.label)
            renamed = _kind(row.after_label)[1]
            if kind in ("equipment", "zodiac", "rune", "imprint"):
                getattr(self, f"_{kind}")(notice, row)
                continue
            slot = names.get(key(name)) or names.get(key(renamed)) or _closest(skills, row)
            if slot is None or kind == "effect":
                self.report.unknown.append(f"{self.hero['name']}: {row.label} ({notice.day})")
                continue
            names.setdefault(key(renamed), slot)
            chains.setdefault((slot, kind), []).append((notice, row))
        for skill in skills:
            slot = skill["slot"]
            texts = self._forms if skill.get("form") else self._texts
            texts(skill, chains.get((slot, "skill")), chains.get((slot, "awakened")))
            if chain := chains.get((slot, "soulburn")):
                self._soulburn(skill, chain)
            if chain := chains.get((slot, "enhancements")):
                self._enhancements(skill, chain)

    def _say(self, skill: dict, what: str = "") -> str:
        return f"Skill {skill['slot']}{what} of {self.hero['name']}"

    def _check(self, what: str, notice: Notice, says: str) -> None:
        self.report.check.append(f"{self.hero['name']}: {what} ({notice.day})")
        self.notes.append(_short(
            f"{what}: changed on {notice.day}, please check in the game."
            + (f" The notice says: {says}" if says else "")))

    def _texts(self, skill: dict, base, awakened) -> None:
        """The description. A source may hold the awakened form; then that one counts."""
        have = skill.get("description") or ""

        def closeness(rows) -> float:
            return max(_alike(_bag(have), _bag(text))
                       for _, row in rows for text in (row.before, row.after))

        chain = base
        # Ours is the form without awakening unless it is plainly the other one. Without a
        # row for that form to compare with, "plainly" means almost word for word.
        if awakened and closeness(awakened) > (closeness(base) if base else 0.9):
            chain = awakened
        if not chain:
            if awakened:  # only the awakened form changed, which we do not hold
                day = awakened[-1][0].day
                self.notes.append(
                    f"Skill {skill['slot']}: its awakened form changed on {day}. The text "
                    f"here is the form without awakening.")
                self.report.unknown.append(f"{self._say(skill, ' awakened')} ({day})")
            return
        notice, row = chain[-1]
        state = standing(have, chain)
        if state == "unsure":
            self._check(f"Skill {skill['slot']}", notice, row.after)
            return
        if state == "old" and row.after:
            skill["description"], skill["source"] = row.after, notice.source
            skill["effects"] = list(dict.fromkeys(
                self.effects[key(name)] for name in self.finder.find(row.after)))
            self.from_notice.setdefault(notice.day, set()).add(skill["slot"])
            self.report.updated.append(f"{self._say(skill)} ({notice.day})")
        else:
            self.report.current.append(f"{self._say(skill)} ({notice.day})")
        for notice, row in chain:
            self._cooldown(skill, row)
        old, new = _kind(chain[-1][1].label)[1], _kind(chain[-1][1].after_label)[1]
        if key(old) != key(new) and key(skill.get("name") or "") == key(old):
            skill["name"] = new  # a reworked skill: what else was known may not hold
            for name in ("passive", "cooldown"):
                skill.pop(name, None)

    def _forms(self, skill: dict, base, awakened) -> None:
        """A skill from the hero's page: each form has its own rows. A page read after the
        notice is only doubted where it plainly still says what the notice took away."""
        improved = skill["form"] == AWAKENED
        rows = [("description" if improved else None, awakened),
                ("maxed" if improved and skill.get("maxed") else "description", base)]
        done = set()
        for place, chain in rows:
            if not chain or place is None or place in done:
                continue
            done.add(place)
            notice, row = chain[-1]
            state = standing(skill[place], chain)
            if state == "unsure":
                state = "current" if self._read_after(notice) else state
            if state == "old" and row.after:
                skill[place] = row.after
                if place == "description":
                    skill["source"] = notice.source
                    skill["effects"] = list(dict.fromkeys(
                        self.effects[key(name)] for name in self.finder.find(row.after)))
                    self.from_notice.setdefault(notice.day, set()).add(skill["slot"])
                self.report.updated.append(f"{self._say(skill)} ({notice.day})")
            elif state == "current":
                self.report.current.append(f"{self._say(skill)} ({notice.day})")
            else:
                self._check(f"Skill {skill['slot']}", notice, row.after)
            for _, row in chain:
                self._cooldown(skill, row)
        # Only the form before the awakening is in the notice, and ours still says the old.
        if improved and base and not awakened and standing(skill["description"], base) == "old":
            self._check(f"Skill {skill['slot']} (awakened)", base[-1][0], base[-1][1].after)

    def _read_after(self, notice: Notice) -> bool:
        return self.read is not None and self.read > notice.day

    def _cooldown(self, skill: dict, row: Row) -> None:
        """The notices give cooldowns as fully enhanced; ours are before enhancements, unless
        the skill is from the hero's page."""
        for before, after in row.extras:
            was, now = _COOLDOWN.search(before), _COOLDOWN.search(after)
            if not (was and now) or skill.get("cooldown") is None:
                continue
            less = 0 if skill.get("form") else sum(
                "-1 turn cooldown" in (step or "") for step in skill.get("enhancements") or ())
            if skill["cooldown"] - less == int(was[1]):
                skill["cooldown"] = int(now[1]) + less

    def _soulburn(self, skill: dict, chain) -> None:
        notice, row = chain[-1]
        have = skill.get("soulburn") or ""

        def words(text: str) -> tuple[list[str], str]:
            cost = _COST.search(text)
            return tokens(_COST.sub("", text)), cost[1] if cost else ""

        def is_like(text: str) -> bool:  # a cost that one side leaves out says nothing
            (ours, cost), (theirs, other) = words(have), words(text)
            return ours == theirs and (cost == other or not cost or not other)

        if is_like(row.after):
            self.report.current.append(f"{self._say(skill, ' soulburn')} ({notice.day})")
        elif any(is_like(step.before) for _, step in chain):
            cost = _COST.search(row.after)
            if row.after:
                skill["soulburn"] = _COST.sub("", row.after).strip() + (
                    f" (-{cost[1]} souls)" if cost else "")
            else:
                skill.pop("soulburn", None)
            self.report.updated.append(f"{self._say(skill, ' soulburn')} ({notice.day})")
        elif not (skill.get("form") and self._read_after(notice)):
            self._check(f"Soulburn of skill {skill['slot']}", notice, row.after)

    def _enhancements(self, skill: dict, chain) -> None:
        notice, row = chain[-1]

        def steps(text) -> list[str]:
            lines = text.split("\n") if isinstance(text, str) else text
            return [line.strip().removeprefix("- ").casefold().replace(" ", "")
                    .replace("turns", "turn") for line in lines if line and line.strip(" -")]

        have = steps(skill.get("enhancements") or ())
        if have == steps(row.after):
            self.report.current.append(f"{self._say(skill, ' enhancements')} ({notice.day})")
        elif any(have == steps(step.before) for _, step in chain):
            skill["enhancements"] = [line.strip().removeprefix("- ").strip()
                                     for line in row.after.split("\n") if line.strip(" -")]
            self.report.updated.append(f"{self._say(skill, ' enhancements')} ({notice.day})")
        else:
            self._check(f"Enhancements of skill {skill['slot']}", notice,
                        row.after.replace("\n", ", "))

    def _equipment(self, notice: Notice, row: Row) -> None:
        options = (self.equipment or {}).get("options") or []

        def alike(a: str, b: str) -> float:
            x, y = Counter(tokens(a)), Counter(tokens(b))
            return (x & y).total() / max((x | y).total(), 1)

        best = None  # how like, place, what stands before the text
        for place, option in enumerate(options):
            named, mark, rest = option.partition(": ")
            for lead, text in (("", option), (named + mark, rest)):
                score = max(alike(text, row.before), alike(text, row.after))
                if text and score >= NEAR_EQUIPMENT and (best is None or score > best[0]):
                    best = score, place, lead, text
        if best is None:
            self._check("Exclusive equipment", notice, row.after)
            return
        _, place, lead, text = best
        if alike(text, row.after) >= alike(text, row.before):
            if not same(text, row.after):  # closer to the new one, yet not it
                self._check("Exclusive equipment", notice, row.after)
                return
            self.report.current.append(f"Equipment of {self.hero['name']} ({notice.day})")
            return
        options[place] = lead + row.after
        self.equipment["source"] = notice.source
        self.report.updated.append(f"Equipment of {self.hero['name']} ({notice.day})")

    def _zodiac(self, notice: Notice, row: Row) -> None:
        if same(self.hero.get("zodiac") or "", row.before):
            self._check("Constellation and stats", notice, row.after)

    def _rune(self, notice: Notice, row: Row) -> None:
        held = " ".join(tokens(" ".join(self.hero.get("skill_tree") or ())))
        if held and " ".join(tokens(row.after)) not in held:
            self.runes.setdefault(notice.day, []).append(row.label)

    def _imprint(self, notice: Notice, row: Row) -> None:
        pass  # imprints are held as values, which the notice's words do not replace

    def finish(self, days: dict[date, str]) -> None:
        dates = {date.fromisoformat(day) for day in self.hero.get("changes") or ()} | set(days)
        self.hero["changes"] = [day.isoformat() for day in sorted(dates)]
        provenance = self.hero.setdefault("provenance", {})
        if max(dates) in days:
            provenance["changes"] = days[max(dates)]
        done = set().union(*self.from_notice.values()) if self.from_notice else set()
        notes = [note for note in (_without(note, done)
                                   for note in self.hero.get("notes") or ()) if note]
        for day, slots in sorted(self.from_notice.items()):
            notes.append(f"Skill {', '.join(map(str, sorted(slots)))}: the text is from the "
                         f"balance notice of {day}, with values as fully enhanced.")
        for day, labels in sorted(self.runes.items()):
            self.report.check.append(f"{self.hero['name']}: skill tree ({day})")
            notes.append(f"Skill tree: {', '.join(labels)} changed on {day}, please check in "
                         "the game.")
        self.hero["notes"] = notes + self.notes


def _without(note: str, done: set[int]) -> str | None:
    """A doubt about a text that the notice has since replaced is over."""
    found = re.match(r"Skill ([\d, ]+): (.*newer collection.*)", note, re.DOTALL)
    if not found:
        return note
    left = [slot for slot in found[1].split(", ") if int(slot) not in done]
    return f"Skill {', '.join(left)}: {found[2]}" if left else None


def _closest(skills: list[dict], row: Row) -> int | None:
    """The skill a row means when its name is not ours: only a near certain likeness."""
    scored = sorted(
        ((max(_alike(_bag(skill.get("description") or ""), _bag(text))
              for text in (row.before, row.after)), skill["slot"]) for skill in skills),
        reverse=True)
    if scored and scored[0][0] >= 0.8 and (len(scored) == 1 or scored[1][0] < scored[0][0]):
        return scored[0][1]
    return None


def _simple(entry: dict, field_name: str, chain, report: PatchReport, mark: bool) -> None:
    """The one text of an artifact or an effect."""
    notice, row = chain[-1]
    state = standing(entry.get(field_name) or "", chain)
    label = f"{entry['name']} ({notice.day})"
    if state == "current":
        report.current.append(label)
    elif state == "old" and row.after:
        entry[field_name], entry["source"] = row.after, notice.source
        report.updated.append(label)
    else:
        report.check.append(label)
        if mark:
            said = f"[Changed on {notice.day}: please check in the game.]"
            text = entry.get(field_name)
            entry[field_name] = f"{text}\n{said}" if text else said


def apply(dataset: dict, notices: list[Notice], read: Mapping[str, date] | None = None
          ) -> PatchReport:
    """Change the joined dataset in place. Notices must come one a day, oldest first. `read`:
    by hero ID, when the page was read that the skills are from."""
    report = PatchReport()
    heroes = {key(hero["name"]): hero for hero in dataset["heroes"]}
    others = {name: {key(entry["name"]): entry for entry in dataset.get(name) or ()}
              for name in ("artifacts", "effects")}
    equipment = {item["hero"]: item for item in dataset.get("exclusive_equipment") or ()}
    effects = {key(item["name"]): item["id"] for item in dataset.get("effects") or ()}
    finder = EffectFinder([item["name"] for item in dataset.get("effects") or ()])
    changed: dict[str, list[tuple[Notice, Row]]] = {}
    days: dict[str, dict[date, str]] = {}
    plain: dict[tuple[str, str], list[tuple[Notice, Row]]] = {}
    for notice in sorted(notices, key=lambda n: n.day):
        for section in notice.sections:
            name = key(section.heading)
            if name in heroes:
                changed.setdefault(name, []).extend((notice, row) for row in section.rows)
                days.setdefault(name, {})[notice.day] = notice.source
                continue
            table = next((table for table, found in others.items() if name in found), None)
            if table is None:
                report.unknown.append(f"{section.heading} ({notice.day})")
                continue
            plain.setdefault((table, name), []).extend(
                (notice, row) for row in section.rows)
    for name, rows in changed.items():
        hero = heroes[name]
        one = _Hero(hero, equipment.get(hero["id"]), finder, effects, report,
                    (read or {}).get(hero["id"]))
        one.apply(rows)
        one.finish(days[name])
    for (table, name), chain in plain.items():
        field_name = "effect" if table == "artifacts" else "description"
        _simple(others[table][name], field_name, chain, report, mark=table == "artifacts")
    _list_sources(dataset, notices, report)
    return report


# Listed only if a notice read from it earlier is still kept and the source is down now.
_E7META = {
    "id": "e7meta", "name": "e7meta (texts from Epic7DB)",
    "attribution": "Skill texts: Epic7DB, collected by e7meta.",
    "url": "https://raw.githubusercontent.com/Joordy18/e7meta/main/public/data/feed.json",
    "permission": "No licence stated. Private use only; not to be published.",
}


def _list_sources(dataset: dict, notices: list[Notice], report: PatchReport) -> None:
    """Every source that is named must be listed, with the newest notice read from it."""
    if not notices:
        return
    report.applied_through = max(n.day for n in notices).isoformat()
    listed = {source["id"]: source for source in dataset["sources"]}
    for notice in sorted(notices, key=lambda n: n.day):
        if notice.source == "e7meta" and notice.source not in listed:
            listed["e7meta"] = dict(_E7META, retrieved=dataset["updated"])
            dataset["sources"].append(listed["e7meta"])
        if notice.source not in SOURCES:
            continue
        if notice.source not in listed:
            listed[notice.source] = dict(SOURCES[notice.source], retrieved=dataset["updated"])
            dataset["sources"].append(listed[notice.source])
        listed[notice.source]["version"] = notice.day.isoformat()


def texts_current_to(catalog: HeroCatalog) -> date | None:
    """The day of the last balance notice applied to the skill texts. None: none was."""
    days = [date.fromisoformat(source.version) for source in catalog.sources
            if source.id in SOURCES and source.version]
    return max(days, default=None)
