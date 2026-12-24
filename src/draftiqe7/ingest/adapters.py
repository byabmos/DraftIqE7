"""One adapter per source. Each turns that source's own format into plain facts.

A fact is a value for one field of one hero, in the shape the hero file uses.
Adapters never see each other; merge.py decides between them.
"""

import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from draftiqe7.ingest.awakening import TABLE, VALUES
from draftiqe7.ingest.fetch import Fetcher, FetchError, Missing
from draftiqe7.ingest.notices import (
    Notice,
    NoticeError,
    Row,
    Section,
    mirror_notice,
    steam_notice,
)
from draftiqe7.ingest.sources import E7BARON, STEAMNEWS

_GITHUB = "https://raw.githubusercontent.com"
_OFFICIAL = "https://static-pubcomm.onstove.com/gameRecord/epic7"

# Codes the publisher lists more than once for one hero. The hero keeps one ID for
# ever, because rosters refer to it.
ALIASES = {"c0001": "c1005", "c0002": "c1005"}

ELEMENTS = {"wind": "Earth"}  # shown differently in the game; others as written
CLASSES = {"assassin": "Thief", "manauser": "Soul Weaver"}
ZODIACS = {
    "ram": "Aries", "bull": "Taurus", "twins": "Gemini", "crab": "Cancer", "lion": "Leo",
    "maiden": "Virgo", "scales": "Libra", "scorpion": "Scorpio", "archer": "Sagittarius",
    "goat": "Capricorn", "waterbearer": "Aquarius", "fish": "Pisces",
}
STATS = {
    "att": "Attack", "att_rate": "Attack", "def": "Defense", "def_rate": "Defense",
    "max_hp": "Health", "max_hp_rate": "Health", "speed": "Speed",
    "cri": "Critical Hit Chance", "cri_dmg": "Critical Hit Damage", "acc": "Effectiveness",
    "res": "Effect Resistance", "coop": "Dual Attack Chance",
}


@dataclass
class SourceData:
    """What one source says. Heroes are keyed by the game's own code."""

    source: dict
    heroes: dict[str, dict] = field(default_factory=dict)
    artifacts: dict[str, dict] = field(default_factory=dict)
    equipment: dict[str, dict] = field(default_factory=dict)  # by hero code
    effects: dict[str, dict] = field(default_factory=dict)  # by effect name
    texts: list[str] = field(default_factory=list)  # current skill texts, no hero named
    witnesses: dict[str, dict[int, str]] = field(default_factory=dict)  # skill texts by hero
    unmatched: list[str] = field(default_factory=list)  # names no official hero has
    notices: list[Notice] = field(default_factory=list)  # balance changes, read from it
    unread: list[str] = field(default_factory=list)  # notices that could not be used


def key(name: str) -> str:
    """Compare names without case, accents or punctuation."""
    folded = unicodedata.normalize("NFKD", name.casefold())
    return "".join(char for char in folded if char.isalnum())


def label(word: str, special: dict[str, str]) -> str | None:
    """A new element or class needs no change here: its own word is used."""
    return special.get(word, word.replace("_", " ").title()) if word else None


def clean(text: str) -> str | None:
    """Remove a source's highlighting marks and stray spaces. Nothing left is None."""
    text = re.sub(r"\r\n?", "\n", text.replace("\u00a0", " "))
    text = "".join(char for char in text if char in "\n\t" or unicodedata.category(char) != "Cc")
    text = re.sub(r"\*\*|\+\+|--(?=\S)|(?<=\S)--", "", text)
    text = re.sub(r"\{\{(?!variable).*?\}\}", "(value unknown)", text)  # a source's own slip
    return re.sub(r"[ \t]+", " ", text).strip() or None


def day(text: str) -> str | None:
    """A date as YYYY-MM-DD, or None if it is not one."""
    parts = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text.strip())
    try:
        return date(*map(int, parts.groups())).isoformat() if parts else None
    except ValueError:  # one source has a 31 November
        return None


def amount(kind: str, value: float) -> str:
    """0.12 as 12%; flat values and Speed as they are."""
    flat = kind in ("att", "def", "max_hp", "speed")
    return f"{value:g}" if flat else f"{round(value * 100, 2):g}%"


def fill(text: str, values: list[dict]) -> str:
    """Put an artifact's numbers in: @ is the first value, @@ the second, and so on."""
    def value(marks: re.Match) -> str:
        number = values[len(marks[0]) - 1]  # an unknown one refuses the whole source
        return f"{number['level1']} (max {number['max']})"
    return re.sub("@+", value, text)


class Names:
    """Finds the official code for a hero or artifact name."""

    def __init__(self, entries: dict[str, str]) -> None:
        self._codes = {key(name): code for code, name in entries.items()}

    def code(self, name: str) -> str | None:
        return self._codes.get(key(name))


def smilegate(fetch: Fetcher) -> SourceData:
    """The publisher's own list: which heroes and artifacts exist for players."""
    data = SourceData({
        "id": "smilegate", "name": "Smilegate (official game record)",
        "attribution": "Epic Seven, its heroes, texts and artwork belong to Smilegate.",
        "url": f"{_OFFICIAL}/epic7_hero.json",
        "permission": "Public files of the official site. Private, non-commercial use; "
                      "artwork unmodified and not to be published.",
    })
    for entry in fetch.json(data.source["url"])["en"]:
        code = ALIASES.get(entry["code"], entry["code"])
        data.heroes[code] = {
            "name": entry["name"], "element": label(entry["attribute_cd"], ELEMENTS),
            "hero_class": label(entry["job_cd"], CLASSES), "rarity": int(entry["grade"]),
        }
    for entry in fetch.json(f"{_OFFICIAL}/epic7_artifact.json")["en"]:
        # Upgrade material is listed with the artifacts, and a few have no name yet.
        if entry["name"] and not entry["code"].startswith("est"):
            data.artifacts[entry["code"]] = {"name": entry["name"]}
    return data


def fribbels(fetch: Fetcher, heroes: Names, artifacts: Names) -> SourceData:
    base = f"{_GITHUB}/fribbels/Fribbels-Epic-7-Optimizer/main/data/cache"
    data = SourceData({
        "id": "fribbels", "name": "Fribbels Epic 7 Optimizer",
        "attribution": "Hero stats: Fribbels Epic 7 Optimizer.", "url": f"{base}/herodata.json",
        "permission": "No licence stated. Private use only; not to be published.",
    })
    for hero in fetch.json(data.source["url"]).values():
        code = ALIASES.get(hero["code"], hero["code"])
        s = hero["calculatedStatus"]["lv60SixStarFullyAwakened"]
        zodiac = ZODIACS.get(hero["zodiac"])
        data.heroes[code] = {
            "name": hero["name"], "element": label(hero["attribute"], ELEMENTS),
            "hero_class": label(hero["role"], CLASSES), "rarity": hero["rarity"],
            "zodiac": zodiac, "awakenings": awakenings(hero["role"], hero["zodiac"]),
            "stats": {
                "Attack": s["atk"], "Health": s["hp"], "Defense": s["def"], "Speed": s["spd"],
                **{name: round(s[short] * 100, 2) for name, short in (
                    ("Critical Hit Chance %", "chc"), ("Critical Hit Damage %", "chd"),
                    ("Dual Attack Chance %", "dac"), ("Effectiveness %", "eff"),
                    ("Effect Resistance %", "efr"))},
            },
        }
        for item in hero.get("ex_equip", [])[:1]:
            stat = item["stat"]
            data.equipment[code] = {
                "name": None,
                "stat": f"{STATS.get(stat['type'], stat['type'])}: from "
                        f"{amount(stat['type'], stat['value'])}",
            }
    for entry in fetch.json(f"{base}/artifactdata.json").values():
        data.artifacts[entry["code"]] = {
            "rarity": entry["rarity"], "hero_class": label(entry["role"], CLASSES)}
    return data


def awakenings(role: str, zodiac: str) -> list[dict] | None:
    steps = TABLE.get(role, {}).get(zodiac)
    if not steps:
        return None
    found = []
    for rank, kind in enumerate(steps, 1):
        late = rank > 3
        gains = [f"{STATS[kind]} +{amount(kind, VALUES[kind] * (2 if late else 1))}"
                 if kind else "Improves a skill"]
        gains += ["Attack +30", "Health +80"] if late else ["Attack +20", "Health +60"]
        found.append({"rank": rank, "effect": ", ".join(gains)})
    return found


def e7meta(fetch: Fetcher, heroes: Names, artifacts: Names) -> SourceData:
    base = f"{_GITHUB}/Joordy18/e7meta/main/public/data"
    raw = fetch.json(f"{base}/skills.json")
    data = SourceData({
        "id": "e7meta", "name": "e7meta (texts from Epic7DB)",
        "attribution": "Skill texts: Epic7DB, collected by e7meta.",
        "url": f"{base}/skills.json", "version": raw["fetchedAt"],
        "permission": "No licence stated. Private use only; not to be published.",
    })
    for code, skills in raw["heroes"].items():
        code = ALIASES.get(code, code)
        found = []
        for slot, skill in enumerate(skills, 1):
            turns = skill.get("cooldown", "")
            names = [effect["name"] for effect in skill["effects"]]
            for effect in skill["effects"]:
                data.effects.setdefault(effect["name"], {"description": clean(effect["text"])})
            found.append({
                "slot": slot, "name": clean(skill["name"]),
                "description": clean(skill["description"]),
                "passive": turns == "Passive", "effect_names": list(dict.fromkeys(names)),
                "enhancements": [clean(step["text"]) for step in skill["upgrades"]],
                "cooldown": int(turns.split()[0]) if turns[:1].isdigit() else (
                    None if turns == "Passive" else 0),
                "soulburn": clean(skill["soulburn"]) if skill.get("soulburn") else None,
            })
        data.heroes[code] = {"skills": found}
    balance = fetch.json(f"{base}/feed.json").get("balance") or {}
    for change in balance.get("changes", []):
        hero = data.heroes.get(ALIASES.get(change.get("code"), change.get("code")))
        if hero is not None:
            hero["changes"] = [balance["date"]]
    _feed_notice(data, balance)
    for code, item in raw["exclusive"].items():
        stat = item.get("stat")
        data.equipment[ALIASES.get(code, code)] = {
            "name": clean(item["name"]),
            "stat": f"{stat['name']}: {stat['min']} to {stat['max']}" if stat else None,
            "options": [": ".join(part for part in map(clean, (o["skill"], o["text"])) if part)
                        for o in item["options"] if clean(o["text"])],
        }
    week = fetch.json(f"{base}/index.json")["periods"][0]
    for code, entry in fetch.json(f"{base}/{week}/gear.json")["artifacts"].items():
        text = clean(entry.get("description") or "")
        data.artifacts[code] = {
            "rarity": entry["grade"],
            "effect": fill(text, entry.get("values", [])) if text else None}
    return data


def _edited(text: str) -> str:
    """The publisher marks corrections to its own notes; the mark is not game text."""
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    return clean(text.replace("(Edited)", "")) or ""


def _feed_notice(data: SourceData, balance: dict) -> None:
    """e7meta's copy of the publisher's latest notice, read like any other notice.

    It is applied by comparing texts, not by the day e7meta last added a hero, which
    says nothing about how old the other texts are.
    """
    if not balance.get("changes"):
        return
    try:
        sections = []
        for change in balance["changes"]:
            rows = []
            for part in change.get("details") or ():
                tags = part.get("tags") or {}
                extras = tuple(zip(tags.get("before") or (), tags.get("after") or ()))
                skill = clean(part["skill"]) or ""
                rows.append(Row(skill, skill, _edited(part.get("before") or ""),
                                _edited(part.get("after") or ""), extras))
            if rows:
                sections.append(Section(clean(change["name"]) or "", tuple(rows)))
        if sections:
            day = date.fromisoformat(balance["date"])
            data.notices.append(Notice(day, "e7meta", tuple(sections)))
    except (KeyError, TypeError, ValueError, AttributeError):
        data.unread.append("The latest notice as e7meta holds it has another form")


ONCE_A_DAY = timedelta(hours=20)  # Steam is not asked again sooner than this
PAUSE = 5  # seconds between two pages of the mirror
# The publisher's notices from before Steam's news, on the mirror: page and day of the patch.
# Each PC reads each page once. A later patch comes from Steam.
MIRRORED = (
    ("11303260", date(2025, 11, 20)), ("11721109", date(2026, 1, 8)),
    ("12378124", date(2026, 3, 12)), ("13253669", date(2026, 5, 7)),
    ("13984282", date(2026, 7, 16)), ("14524321", date(2026, 9, 17)),
)


def steamnews(fetch: Fetcher, heroes: Names, artifacts: Names) -> SourceData:
    """The publisher's own posts, from Steam's public news service."""
    data = SourceData(dict(STEAMNEWS))
    url = data.source["url"]
    age = fetch.age(url)
    recent = age is not None and abs(age) < ONCE_A_DAY  # a copy just written too
    try:
        answer = json.loads(fetch.get(url, reuse=recent).decode("utf-8-sig"))
        posts = [post for post in answer["appnews"]["newsitems"]
                 if post["feedname"] == "steam_community_announcements"]
    except (ValueError, KeyError, TypeError) as error:
        raise FetchError("Steam's news has another form") from error
    for post in posts:
        try:
            posted = datetime.fromtimestamp(post["date"], UTC).date()
            notice = steam_notice(post["title"], posted, post["contents"])
        except (NoticeError, KeyError, TypeError, ValueError, OverflowError) as error:
            data.unread.append(f"{post.get('title')}: {error}")
            continue
        if notice:
            data.notices.append(notice)
    return data


def e7baron(fetch: Fetcher, heroes: Names, artifacts: Names) -> SourceData:
    """The older notices, from a mirror of them. A server that refuses is left alone."""
    data = SourceData(dict(E7BARON))
    for page, day in MIRRORED:
        url = f"{data.source['url']}{page}"
        fetch.pause(url, PAUSE)
        try:
            data.notices.append(mirror_notice(
                fetch.get(url, reuse=True).decode("utf-8"), day))
        except (NoticeError, UnicodeError) as error:
            fetch.drop(url)  # not what was wanted, so it is not kept as if it were
            data.unread.append(f"The notice of {day}: {error}")
        except Missing:
            data.unread.append(f"The notice of {day} is not there")
        except FetchError:
            if not data.notices:
                raise
            data.unread.append(f"The notice of {day} and later could not be fetched")
            break
    return data


def epicsevenbuilds(fetch: Fetcher, heroes: Names, artifacts: Names) -> SourceData:
    url = f"{_GITHUB}/Takasss/EpicSevenBuilds/main/data/stove_imprints.json"
    data = SourceData({
        "id": "epicsevenbuilds", "name": "EpicSevenBuilds",
        "attribution": "Imprints: EpicSevenBuilds. Awakening table from its code: "
                       "MIT License, Copyright (c) 2026 Takasss.",
        "url": url,
        "permission": "MIT for its code only; game data stays with its owners. Private use "
                      "only; not to be published.",
    })
    # The order of the four places was found by comparing 342 heroes with E7 Sidekick.
    places = ("right", "bottom", "top", "left")
    for code, entry in fetch.json(url)["heroes"].items():
        used = [place for place, on in zip(places, entry["positions"], strict=True) if on]
        texts = []
        for title, name in (("liberacao", f"Release ({', '.join(used)})"),
                            ("concentracao", "Concentration")):
            part = entry["imprints"].get(title)
            if part:
                grades = ", ".join(f"{g} {amount(part['tipo'], v)}" for g, v in part["graus"])
                texts.append(f"{name}: {STATS.get(part['tipo'], part['tipo'])} {grades}")
        data.heroes[ALIASES.get(code, code)] = {"imprints": texts}
    data.texts = _current_texts(fetch)
    return data


def _current_texts(fetch: Fetcher) -> list[str]:
    """Current English skill texts, kept there as the originals of translations."""
    found: dict[str, None] = {}
    for number in range(1, 40):
        try:
            batch = fetch.json(f"{_GITHUB}/Takasss/EpicSevenBuilds/main/translations/"
                               f"batch_skills_{number:02}.json")
        except Missing:
            if number > 1 and found:
                break
            continue
        found.update(dict.fromkeys(text for text in map(clean, batch) if text))
    return list(found)


def guide_names(fetch: Fetcher, code: str) -> list[str] | None:
    """A hero's three skill names, in order, from the publisher's guide."""
    base = f"{_GITHUB}/Joordy18/e7meta/main/public/data"
    try:
        week = fetch.json(f"{base}/index.json")["periods"][0]
        names = fetch.json(f"{base}/{week}/hero/{code}.json")["skills"]
    except (FetchError, KeyError, IndexError):
        return None
    return names if len(names) == 3 and all(names) else None


def excoff(fetch: Fetcher, heroes: Names, artifacts: Names) -> SourceData:
    url = (f"{_GITHUB}/EXCOFFee/EXCOFF-E7-Builder-and-Guides/main/api/database/data/"
           "hero_fixes_2026_10_27.json")
    raw = fetch.json(url)
    data = SourceData({
        "id": "excoff", "name": "EXCOFF E7 Builder",
        "attribution": "Some skill texts: EXCOFF E7 Builder, MIT License, "
                       "Copyright (c) 2024 EXCOFFee.",
        "url": url,
        "permission": "MIT for the software; game content stays with Smilegate. Private use "
                      "only; not to be published.",
        "version": raw["_meta"]["generated_at"],
    })
    for hero in raw["heroes"]:
        skills = [{
            "slot": int(slot[1:]), "name": clean(skill["name"]),
            "description": clean(skill["description"]), "cooldown": skill.get("cooldown"),
        } for slot, skill in (hero.get("skills") or {}).items() if skill.get("description")]
        if skills:
            data.witnesses[hero["hero_code"]] = {s["slot"]: s["description"] for s in skills}
            data.heroes[hero["hero_code"]] = {
                "skills": skills,
                "note": "Skill values are shown fully enhanced; enhancements are unknown.",
            }
    return data


def sidekick(fetch: Fetcher, heroes: Names, artifacts: Names) -> SourceData:
    base = f"{_GITHUB}/tsukiyakii4uu/e7-e7-sidekick-resources/main"
    patches = fetch.json(f"{base}/hero-adjustments.json")
    data = SourceData({
        "id": "sidekick", "name": "E7 Sidekick Resources",
        "attribution": "Release dates and balance history: E7 Sidekick Resources, "
                       "MIT License, Copyright (c) 2025 Travis Ma.",
        "url": f"{base}/heroes.json", "permission": "MIT License.",
        "version": max(patch["patchDate"] for patch in patches),
    })
    for hero in fetch.json(data.source["url"]):
        code = heroes.code(hero["name"])
        if code is None:
            data.unmatched.append(hero["name"])
            continue
        data.heroes[code] = {
            "rarity": int(hero["stars"]), "zodiac": hero["zodiac"],
            "released": day(hero["releasedOn"]), "changes": [],
        }
        parts = [hero[f"skill{n}"].partition("Skill Tree:") for n in "123"]
        data.witnesses[code] = {n: clean(text) or "" for n, (text, _, _) in enumerate(parts, 1)}
        tree = [f"Skill {n}: {clean(extra)}" for n, (_, _, extra) in enumerate(parts, 1)
                if clean(extra)]
        if tree:
            data.heroes[code]["skill_tree"] = tree
        options = [clean(text) for n in "123" for text in hero[f"skill{n}EE"]]
        if hero["statEE"] and options:
            stat, value = hero["statEE"].split(",")
            data.equipment[code] = {
                "name": None,
                "stat": f"{stat}: up to {value}", "options": options,
            }
    for patch in patches:
        for entry in patch["entries"]:
            if entry["type"] == "Hero":
                code = heroes.code(entry["name"])
                if code in data.heroes:
                    data.heroes[code]["changes"].append(patch["patchDate"])
                else:
                    data.unmatched.append(entry["name"])
    for entry in fetch.json(f"{base}/artifacts.json"):
        code = artifacts.code(entry["name"])
        if code and not entry["expiredOn"]:
            data.artifacts[code] = {"rarity": int(entry["stars"]), "effect": clean(entry["skill"])}
    for entry in fetch.json(f"{base}/buffs.json"):
        data.effects.setdefault(entry["name"], {
            "kind": entry["type"], "description": clean(entry["description"])})
    return data


def ceciliabot(fetch: Fetcher, heroes: Names, artifacts: Names) -> SourceData:
    base = f"{_GITHUB}/CeciliaBot/CeciliaBot.github.io/master/data"
    data = SourceData({
        "id": "ceciliabot", "name": "CeciliaBot",
        "attribution": "Zodiac check and recent release dates: CeciliaBot.",
        "url": f"{base}/HeroDatabase.json",
        "permission": "No licence stated. Public files only, never its API. Private use only; "
                      "not to be published.",
    })
    slugs = {}
    for slug, hero in fetch.json(data.source["url"]).items():
        slugs[slug] = hero["id"]
        data.heroes[hero["id"]] = {
            "name": hero["name"], "element": label(hero["attribute"], ELEMENTS),
            "hero_class": label(hero["role"], CLASSES), "rarity": hero["rarity"],
            "zodiac": ZODIACS.get(hero["zodiac"]),
        }
    for banner in ("covenant", "mystic"):
        for event in fetch.json(f"{base}/timeline/{banner}.json"):
            start = event["dt"][0]
            for hero in event.get("c", []):
                code = slugs.get(hero["id"])
                if code and hero.get("new") and isinstance(start, str):
                    known = data.heroes[code].get("released", "9999")
                    data.heroes[code]["released"] = min(known, start[:10])
    return data


NEWEST = ("Bunny Girl Great Detective Moro", "Bunny Girl Mafia Yufine",
          "Bunny Girl Maid Cecilia", "Nil", "Psyche")


def meowtoko(fetch: Fetcher, heroes: Names, artifacts: Names) -> SourceData:
    base = f"{_GITHUB}/Motokochi/Meowtoko-E7-Tool/main/support/New-Character"
    data = SourceData({
        "id": "meowtoko", "name": "Meowtoko E7 Tool",
        "attribution": "Skill texts of the newest heroes: Meowtoko E7 Tool.",
        "url": f"{base}/Psyche.json",
        "permission": "Declared UNLICENSED: no rights are granted. Private use only; not to be "
                      "published.",
    })
    for name in NEWEST:
        raw = fetch.json(f"{base}/{name.replace(' ', '%20')}.json")
        hero = raw["character"]
        data.source["version"] = max(
            data.source.get("version", ""), raw["sources"][0]["collectedAt"])
        skills = []
        for slot in (1, 2, 3):
            # The tool adds remarks about its own preview after the game's text.
            lines = [line for line in hero["skills"][f"s{slot}"]["notes"].splitlines()
                     if "preview" not in line.casefold()]
            skills.append({"slot": slot, "name": None, "description": clean("\n".join(lines))})
        data.heroes[hero["gameCode"]] = {
            "name": hero["name"], "zodiac": hero["zodiac"], "released": day(hero["releaseDate"]),
            "skills": skills,
            "note": "Only the skill texts are known: names, cooldowns, soulburn and "
                    "enhancements are missing.",
        }
    return data


Adapter = Callable[[Fetcher, Names, Names], SourceData]
# In order of trust: for each field the first source that has it is used.
ADAPTERS: tuple[Adapter, ...] = (
    fribbels, e7meta, epicsevenbuilds, excoff, sidekick, ceciliabot, meowtoko,
    steamnews, e7baron,
)
