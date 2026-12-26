"""Comparing two releases of the hero data."""

import hashlib
import json
from collections.abc import Iterable
from datetime import timedelta

from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.updates.channel import Changes

# Only these differ when the same facts are collected on another day.
_DATED = ("data_version", "updated", "sources")
FIELDS = {
    "name": "name", "element": "element", "hero_class": "class", "rarity": "rarity",
    "zodiac": "zodiac", "stats": "stats", "skills": "skills", "awakenings": "awakenings",
    "imprints": "imprints", "skill_tree": "skill tree", "released": "release date",
    "changes": "balance dates", "icon": "icon", "portrait": "portrait",
    "version_of": "original hero",
}
RECENT = timedelta(days=30)  # sources take a while to name a balance patch
_PATCHED = "Changed on "  # how the note about a balance patch begins; see ingest/adapters.py


def digest(dataset: dict) -> str:
    """Tells whether two releases hold the same facts, whenever they were collected."""
    facts = {name: value for name, value in dataset.items() if name not in _DATED}
    facts["heroes"] = [hero | {"notes": sorted(hero.get("notes") or ())}
                       for hero in dataset["heroes"]]  # their order says nothing
    return hashlib.sha256(json.dumps(
        facts, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def keep_history(dataset: dict, before: dict) -> None:
    """Balance patches known earlier stay known. The sources name only the latest one."""
    known = {hero["id"]: hero for hero in before.get("heroes", [])}
    listed = {source["id"] for source in dataset["sources"]}
    for hero in dataset["heroes"]:
        old = known.get(hero["id"])
        if old is None:
            continue
        dates, earlier = set(hero.get("changes") or ()), set(old.get("changes") or ())
        if earlier - dates:
            hero["changes"] = sorted(dates | earlier)
            source = (old.get("provenance") or {}).get("changes")
            if not dates and source in listed:
                hero.setdefault("provenance", {})["changes"] = source
        # Texts that were older than a patch still are, as long as they are the same.
        if hero.get("skills") == old.get("skills"):
            notes = hero.setdefault("notes", [])
            notes += [note for note in old.get("notes") or ()
                      if note.startswith(_PATCHED) and note not in notes]


def _forms(hero: dict) -> bool:
    return any(skill.get("form") for skill in hero.get("skills") or ())


def keep_forms(dataset: dict, before: dict) -> None:
    """Skill texts as in World Arena stay known where the hero's page is not on this PC, for
    example after a data pack, unless the game has changed the hero since."""
    known = {hero["id"]: hero for hero in before.get("heroes", [])}
    sources = {source["id"]: source for source in before.get("sources", [])}
    listed = {source["id"] for source in dataset["sources"]}
    effects = {effect["id"] for effect in dataset.get("effects") or ()}
    for hero in dataset["heroes"]:
        old = known.get(hero["id"])
        if old is None or _forms(hero) or not _forms(old) or (
                set(hero.get("changes") or ()) - set(old.get("changes") or ())):
            continue
        named = {skill["source"] for skill in old["skills"] if skill.get("source")}
        if not named <= sources.keys() or not effects.issuperset(
                effect for skill in old["skills"] for effect in skill.get("effects") or ()):
            continue
        hero["skills"], hero["notes"] = old["skills"], old.get("notes") or []
        dataset["sources"] += [sources[one] for one in sorted(named - listed)]
        listed |= named


def same_but_texts(a: dict, b: dict) -> bool:
    """Whether two releases differ in nothing but the texts of skills and what goes with them."""
    def bare(dataset: dict) -> str:
        return digest({name: value for name, value in dataset.items()
                       if name not in ("notice", "schema_version")} | {
            "heroes": [{name: value for name, value in hero.items()
                        if name not in ("skills", "notes", "provenance")}
                       for hero in dataset["heroes"]]})
    return bare(a) == bare(b)


def _facts(hero: Hero) -> dict[str, object]:
    return {label: getattr(hero, field) for field, label in FIELDS.items()}


def _parts(hero: Hero) -> set[str]:
    """Every single thing known about a hero, down to the parts of each skill."""
    parts = {label for label, value in _facts(hero).items() if value is not None}
    for skill in hero.skills or ():
        for name in ("name", "description", "cooldown", "enhancements"):  # many have no soulburn
            if getattr(skill, name) is not None:
                parts.add(f"skill {skill.slot} {name}")
    return parts


def _missing(what: str, old: Iterable | None, new: Iterable | None) -> list[str]:
    here = {item.id for item in new or ()}
    return [f"{item.name} ({what})" for item in old or () if item.id not in here]


def compare(old: HeroCatalog, new: HeroCatalog) -> Changes:
    before = {hero.id: hero for hero in old.heroes}
    fresh, changed, lost, game = [], [], [], []
    for hero in new.heroes:
        earlier = before.get(hero.id)
        if earlier is None:
            fresh.append(hero.name)
            game.append(f"New hero {hero.name}")
            continue
        was, now = _facts(earlier), _facts(hero)
        if differ := [label for label in now if was[label] != now[label]]:
            changed.append(f"{hero.name} ({', '.join(differ)})")
        if gone := sorted(_parts(earlier) - _parts(hero)):
            lost.append(f"{hero.name} ({', '.join(gone)})")
        if patches := sorted(set(hero.changes or ()) - set(earlier.changes or ())):
            # An older date only means that a source has filled a gap in the history.
            if patches[-1] >= old.updated - RECENT:
                game.append(f"Balance change of {hero.name} on {patches[-1]}")
    lost += _missing("hero", old.heroes, new.heroes)
    lost += _missing("artifact", old.artifacts, new.artifacts)
    lost += _missing("exclusive equipment", old.exclusive_equipment, new.exclusive_equipment)
    for what in ("artifacts", "exclusive_equipment", "effects"):
        had = {item.id: item for item in getattr(old, what) or ()}
        items = getattr(new, what) or ()
        changed += [f"{item.name}" for item in items if item.id in had and item != had[item.id]]
        fresh += [item.name for item in items if had and item.id not in had]
    # The first collection is not a change of the game.
    return Changes(tuple(fresh), tuple(changed), tuple(lost), tuple(game) if before else ())
