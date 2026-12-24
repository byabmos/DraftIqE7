"""Joins what the sources say into one hero dataset, and reports the gaps."""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from draftiqe7.ingest.adapters import SourceData, key
from draftiqe7.ingest.texts import EffectFinder, TextReport, refresh
from draftiqe7.models.hero import SCHEMA_VERSION

NAMESPACE = "e7"
FIELDS = ("zodiac", "stats", "awakenings", "skills", "imprints", "released", "skill_tree")
# Facts that several sources state, so that a disagreement means something.
CHECKED = ("name", "element", "hero_class", "rarity", "zodiac", "released")
DERIVED = {
    "id": "draftiqe7", "name": "DRAFTIQᴱ⁷",
    "attribution": "Awakening bonuses and links between hero versions: worked out by this app.",
    "url": "docs/hero_import.md", "permission": "Our own work.",
}


@dataclass
class Report:
    playable: int = 0
    disagreements: list[str] = field(default_factory=list)
    not_playable: dict[str, list[str]] = field(default_factory=dict)  # by source
    unmatched: dict[str, list[str]] = field(default_factory=dict)
    repeated: list[str] = field(default_factory=list)  # possible duplicate heroes
    missing: dict[str, list[str]] = field(default_factory=dict)  # field: hero names
    skill_texts: TextReport = field(default_factory=TextReport)
    gaps_in_skills: dict[str, list[str]] = field(default_factory=dict)
    failed_sources: dict[str, str] = field(default_factory=dict)  # by source, and why
    unread_notices: list[str] = field(default_factory=list)  # balance notices not used
    patches: object = None  # what the balance notices changed (patches.PatchReport)


def hero_id(code: str) -> str:
    return f"{NAMESPACE}:{code}"


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")[:80] or "unnamed"


def originals(roster: dict[str, dict]) -> dict[str, str]:
    """Alternate versions and the hero each belongs to.

    Specialty changes share their number with the hero they come from (c3003 and
    c4003). Other versions carry the original's whole name inside their own.
    """
    found = {}
    names = {code: hero["name"].casefold() for code, hero in roster.items()}
    for code, name in names.items():
        parent = f"c3{code[2:]}" if code.startswith("c4") else None
        if parent in roster:
            found[code] = parent
            continue
        inside = [
            other for other, short in names.items()
            if other != code and len(short) < len(name)
            and re.search(rf"(?<!\w){re.escape(short)}(?!\w)", name)
        ]
        if inside:
            found[code] = max(inside, key=lambda other: (len(names[other]), other))
    # A version of a version belongs to the original.
    for code in found:
        while found[code] in found:
            found[code] = found[found[code]]
    return found


def specialty_bonuses(skills: list[dict], other: dict[int, str]) -> list[str]:
    """Skill tree bonuses, where a source runs them into the skill texts.

    They are the sentences that name one of the hero's own skills and that the
    plain text of the skill does not have.
    """
    names = [key(skill["name"]) for skill in skills if skill.get("name")]
    plain = key(" ".join(skill["description"] for skill in skills))
    found = []
    for slot, text in sorted(other.items()):
        extra = [sentence for sentence in re.split(r"(?<=[.)])\s+", text)
                 if any(name in key(sentence) for name in names) and key(sentence) not in plain]
        if extra:
            found.append(f"Skill {slot}: {' '.join(extra)}")
    return found


def merge(
    official: SourceData,
    others: list[SourceData],
    today: date,
    skill_names: Callable[[str], list[str] | None] = lambda code: None,
) -> tuple[dict, Report]:
    """The dataset, in the documented file format, and what is wrong with it."""
    report = Report(playable=len(official.heroes))
    everyone = [official, *others]
    for data in others:
        extra = [f"{hero.get('name', code)} ({code})" for code, hero in data.heroes.items()
                 if code not in official.heroes]
        if extra:
            report.not_playable[data.source["id"]] = sorted(extra)
        if data.unmatched:
            report.unmatched[data.source["id"]] = sorted(set(data.unmatched))
    counts = Counter(key(hero["name"]) for hero in official.heroes.values())
    report.repeated = sorted(
        f"{hero['name']} ({code})" for code, hero in official.heroes.items()
        if counts[key(hero["name"])] > 1)

    effects = _effects(others)
    finder = EffectFinder([item["name"] for item in effects.values()])
    renewed = _renew(official, others, report)
    parents = originals(official.heroes)
    heroes = []
    for code, base in official.heroes.items():
        hero = {"id": hero_id(code), "source": official.source["id"], **base}
        provenance = dict.fromkeys(base, official.source["id"])
        notes = []
        for name in FIELDS:
            for data in others:
                value = data.heroes.get(code, {}).get(name)
                if value not in (None, [], {}):
                    hero[name] = value
                    provenance[name] = data.source["id"]
                    if name == "skills" and "note" in data.heroes[code]:
                        notes.append(data.heroes[code]["note"])
                    break
        dates = {(day, data.source["id"]) for data in others
                 for day in data.heroes.get(code, {}).get("changes") or ()}
        if dates:
            hero["changes"] = sorted({day for day, _ in dates})
            provenance["changes"] = max(dates)[1]
        if "awakenings" in hero:  # worked out from class and zodiac, not stated by a source
            provenance["awakenings"] = DERIVED["id"]
        for name in CHECKED:
            if name not in hero:
                continue
            for data in others:
                said = data.heroes.get(code, {}).get(name)
                same = key(said) == key(hero[name]) if name == "name" and said else (
                    said == hero[name])
                if said not in (None, "") and not same:
                    note = f"{name.replace('_', ' ').capitalize()}: {data.source['name']} says " \
                           f"{said}, {_name(everyone, provenance[name])} says {hero[name]}."
                    notes.append(note)
                    report.disagreements.append(f"{base['name']}. {note}")
        if hero.get("skills"):
            names = None
            if not all(skill.get("name") for skill in hero["skills"]):
                names = skill_names(code)
            hero["skills"], more = _skills(
                hero["skills"], effects, finder, names, renewed.get(code, {}))
            notes += more
            for gap in ("name", "cooldown", "enhancements", "passive"):
                if any(skill.get(gap) is None for skill in hero["skills"]):
                    if gap == "cooldown" and all(
                            "cooldown" in skill or skill.get("passive")
                            for skill in hero["skills"]):
                        continue
                    report.gaps_in_skills.setdefault(gap, []).append(base["name"])
        if code in parents:
            hero["version_of"] = hero_id(parents[code])
            provenance["version_of"] = DERIVED["id"]
        if code.startswith("c4") and "skill_tree" not in hero:
            for data in others:
                tree = specialty_bonuses(hero.get("skills") or [], data.witnesses.get(code, {}))
                if tree:
                    hero["skill_tree"], provenance["skill_tree"] = tree, data.source["id"]
                    break
        unsettled = [label.rpartition(" ")[2] for label in report.skill_texts.unsettled
                     if label.startswith(f"{base['name']} ({code}),")]
        if unsettled:
            notes.append(f"Skill {', '.join(unsettled)}: a newer collection may word this "
                         "differently, but the match is not certain. Check it in the game.")
        hero["provenance"] = provenance
        hero["notes"] = notes
        for name in FIELDS:
            if not hero.get(name) and (name != "skill_tree" or code.startswith("c4")):
                report.missing.setdefault(name, []).append(base["name"])
        heroes.append({name: value for name, value in hero.items() if value is not None})
    heroes.sort(key=lambda hero: (key(hero["name"]), hero["id"]))

    sources = [*(data.source for data in everyone), DERIVED]
    dataset = {
        "schema_version": SCHEMA_VERSION, "dataset_kind": "verified",
        "data_version": today.isoformat(), "updated": today.isoformat(),
        "notice": "Private household use only. Contains material belonging to Smilegate and "
                  "others; do not publish. See docs/data_sources.md.",
        "elements": _ordered(hero["element"] for hero in heroes),
        "classes": _ordered(hero["hero_class"] for hero in heroes),
        "sources": [{**source, "retrieved": today.isoformat()} for source in sources],
        "effects": list(effects.values()),
        "artifacts": _artifacts(official, others),
        "exclusive_equipment": _equipment(official, others),
        "heroes": heroes,
    }
    return dataset, report


def _name(everyone: list[SourceData], source_id: str) -> str:
    return next(d.source["name"] for d in everyone if d.source["id"] == source_id)


def _ordered(values) -> list[str]:
    """Most common first, so a brand-new element comes last."""
    return [value for value, _ in sorted(Counter(values).items(), key=lambda i: (-i[1], i[0]))]


def _effects(others: list[SourceData]) -> dict[str, dict]:
    """Effects by comparable name. One source has the texts, another the kinds."""
    found: dict[str, dict] = {}
    for data in others:
        for name, entry in data.effects.items():
            item = found.setdefault(key(name), {
                "id": f"{NAMESPACE}:effect-{_slug(name)}", "name": name, "kind": "mechanic",
                "description": entry["description"], "source": data.source["id"]})
            if "kind" in entry:
                item["kind"] = entry["kind"]
    taken: Counter = Counter()
    for item in found.values():  # different names can shorten to the same ID
        taken[item["id"]] += 1
        if taken[item["id"]] > 1:
            item["id"] += f"-{taken[item['id']]}"
    return found


def _renew(
    official: SourceData, others: list[SourceData], report: Report
) -> dict[str, dict[int, tuple[str, str]]]:
    """By hero and slot: a more recent text and the source it comes from."""
    newer = next((data for data in others if data.texts), None)
    if newer is None:
        return {}
    skills, witnesses, codes = {}, {}, {}
    for code, base in official.heroes.items():
        owner = next((data for data in others if data.heroes.get(code, {}).get("skills")), None)
        if owner is None:
            continue
        # Names repeat between heroes only by mistake; the code keeps them apart.
        name = f"{base['name']} ({code})"
        codes[name] = code
        for skill in owner.heroes[code]["skills"]:
            where = (name, skill["slot"])
            skills[where] = skill["description"]
            witnesses[where] = [
                data.witnesses[code][skill["slot"]] for data in others
                if data.witnesses.get(code, {}).get(skill["slot"])]
    changes, report.skill_texts = refresh(skills, newer.texts, witnesses)
    found: dict[str, dict[int, tuple[str, str]]] = {}
    for (name, slot), text in changes.items():
        found.setdefault(codes[name], {})[slot] = (text, newer.source["id"])
    return found


def _skills(
    skills: list[dict],
    effects: dict[str, dict],
    finder: EffectFinder,
    names: list[str] | None,
    renewed: dict[int, tuple[str, str]],
) -> tuple[list[dict], list[str]]:
    ready, notes = [], []
    for skill in skills:
        slot = skill["slot"]
        entry = {name: value for name, value in skill.items()
                 if name != "effect_names" and value is not None}
        listed = skill.get("effect_names") or []
        if slot in renewed:
            entry["description"], entry["source"] = renewed[slot]
            listed = []  # they belonged to the older text
        entry["name"] = skill.get("name") or (names[slot - 1] if names else None)
        mentioned = finder.find(entry["description"])
        entry["effects"] = list(dict.fromkeys(
            effects[key(name)]["id"] for name in (*listed, *mentioned)))
        ready.append(entry)
    if renewed:
        notes.append("Skill " + ", ".join(map(str, sorted(renewed))) + ": the text was out of "
                     "date and comes from a newer collection. Cooldown, enhancements and "
                     "numbers that enhancements change may still be older.")
    return ready, notes


def _artifacts(official: SourceData, others: list[SourceData]) -> list[dict]:
    ready = []
    names: Counter = Counter(entry["name"] for entry in official.artifacts.values())
    for code, base in official.artifacts.items():
        known = [data for data in others if code in data.artifacts]
        # The publisher's file repeats some names under codes nothing else knows.
        if not known and names[base["name"]] > 1:
            continue
        entry = {"id": hero_id(code), "name": base["name"], "hero_class": None,
                 "source": official.source["id"]}
        for data in known:
            for field_name in ("rarity", "effect"):
                entry.setdefault(field_name, data.artifacts[code].get(field_name))
                if entry[field_name] is None:
                    del entry[field_name]
            if "hero_class" in data.artifacts[code]:
                entry["hero_class"] = data.artifacts[code]["hero_class"]
                entry["any_class"] = entry["hero_class"] is None
        if "effect" in entry:
            entry["source"] = next(
                d.source["id"] for d in known if d.artifacts[code].get("effect"))
        ready.append(entry)
    return sorted(ready, key=lambda item: (key(item["name"]), item["id"]))


def _equipment(official: SourceData, others: list[SourceData]) -> list[dict]:
    """The fullest description of each hero's exclusive equipment."""
    ready = []
    for code in official.heroes:
        known = [data for data in others if code in data.equipment]
        if not known:
            continue
        best = max(known, key=lambda data: len(data.equipment[code].get("options", [])))
        item = best.equipment[code]
        options = [text for text in (item.get("stat"), *item.get("options", [])) if text]
        entry = {"id": f"{NAMESPACE}:ee-{code}", "hero": hero_id(code),
                 "name": item["name"] or f"Exclusive equipment of {official.heroes[code]['name']}",
                 "source": best.source["id"]}
        if options:
            entry["options"] = options
        ready.append(entry)
    return ready
