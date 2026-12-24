"""Save files written for the tests, in the shape the Fribbels Optimizer writes.

Every hero and artifact is invented. The fields are those of the program's public source
code (docs/account_import.md); none of this was taken from anyone's real file.
"""

import json

SLOTS = ("Weapon", "Helmet", "Armor", "Necklace", "Ring", "Boots")
MAINS = {"Weapon": "Attack", "Helmet": "Health", "Armor": "Defense",
         "Necklace": "CriticalHitChancePercent", "Ring": "EffectResistancePercent",
         "Boots": "Speed"}


def stat(kind, value, rolls=1, **changes):
    return {"type": kind, "value": value, "rolls": rolls, "ingameRolls": rolls,
            "modified": False, **changes}


def item(identity, gear="Weapon", *, wearer=None, **changes):
    """A piece as Gson writes it: a field without a value is left out."""
    substats = [stat("AttackPercent" if gear != "Armor" else "Speed", 8),
                stat("HealthPercent", 7), stat("EffectivenessPercent", 6),
                stat("CriticalHitDamagePercent", 5)]
    main = {"type": MAINS[gear], "value": 100}
    numbers = {"Attack": 0, "Speed": 0, "mainType": main["type"], "mainValue": 100}
    made = {
        "gear": gear, "rank": "Epic", "set": "SpeedSet", "enhance": 15, "level": 85,
        "main": main, "substats": substats, "name": "Sample Piece",
        "augmentedStats": numbers, "reforgedStats": numbers, "material": "Hunt",
        "mconfidence": "99", "id": identity, "ingameId": "123456789",
        "ingameEquippedId": "undefined",
        "locked": False, "disableMods": False, "reforgeable": 1, "upgradeable": 1,
        "convertable": 0, "alreadyEquipped": 0, "priority": 0, "wss": 60, "reforgedWss": 70,
        "dpsWss": 50, "supportWss": 20, "combatWss": 40, "allowedMods": "|Speed|"}
    if wearer:
        made |= {"equippedById": wearer["id"], "equippedByName": wearer["name"]}
    return made | changes


def hero(identity, name, **changes):
    return {
        "atk": 0, "hp": 0, "def": 0, "cr": 0, "cd": 0, "eff": 0, "res": 0, "dac": 0, "spd": 0,
        "id": identity, "name": name, "index": 1, "rarity": 5, "stars": 6, "attribute": "fire",
        "role": "warrior", "bonusSpeed": 0, "sets": [0] * 24, "cp": 0, "equipment": {},
        "builds": [], "skills": {}, **changes}


def dress(owner, *, start=1, **changes):
    """Six pieces for a hero, stated on both sides as the program does."""
    pieces = [item(f"{owner['id']}-{number}", gear, wearer=owner, **changes)
              for number, gear in enumerate(SLOTS, start)]
    owner["equipment"] = {piece["gear"]: piece for piece in pieces}
    return pieces


def build(pieces, name="Sample build", **changes):
    return {"items": [piece["id"] for piece in pieces], "name": name, "mods": [None] * 6,
            "spd": 200, **changes}


def account():
    """Three heroes, one of them unknown to the sample hero data, and two loose pieces."""
    one = hero("h1", "Sample Hero 1", spd=231, artifactName="Sample Ring", artifactLevel="30",
               imprintNumber="7.2", eeNumber="10")
    two = hero("h2", "sample héro 2", spd=180, artifactName="None", artifactLevel="None",
               imprintNumber="None", eeNumber="None")
    stranger = hero("h3", "Sample Stranger")
    worn = dress(one) + dress(two, set="CriticalSet", rank="Heroic", level=88)
    one["builds"] = [build(worn[:6]), build(worn[:6], "Planned", mods=[{"x": 1}] + [None] * 5)]
    loose = [item("loose-1", "Ring", locked=True, enhance=0, level=90),
             item("loose-2", "Boots", set="PursuitSet")]
    return {"heroes": [one, two, stranger], "items": worn + loose}


def content(data):
    return json.dumps(data).encode()


def write(folder, data, name="autosave.json"):
    path = folder / name
    path.write_bytes(data if isinstance(data, bytes) else content(data))
    return path
