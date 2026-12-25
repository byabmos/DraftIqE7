"""The words of the skill texts: names of buffs, stats and verbs, in small letters.

These are the game's own terms, not sentences of its texts.
"""

# Misspelt in the texts themselves. Only what can mean nothing else.
SPELLING = {
    "deait": "dealt", "proprotional": "proportional", "beofre": "before", "befoer": "before",
    "swiit": "swift", "attacksthe": "attacks the", "portional": "proportional",
    "resistenace": "resistance", "reistance": "resistance", "lncinerate": "incinerate",
    "op": "up", "recover's": "recovers", "debait": "debuff", "agianst": "against", "allies.": "allies", "inlicts": "inflicts", "inflcts": "inflicts",
}

VERBS = {}  # every form -> the plain verb and its form: "s", "ing", "ed" or "" for the plain one


def _verb(plain: str, s: str = "", ing: str = "", ed: str = "") -> None:
    stem = plain.removesuffix("e")
    VERBS[plain] = plain, ""
    VERBS[s or plain + "s"] = plain, "s"
    VERBS[ing or stem + "ing"] = plain, "ing"
    VERBS[ed or stem + "ed"] = plain, "ed"


for _word in ("attack", "increase", "decrease", "reduce", "inflict", "grant", "gain", "recover",
              "heal", "revive", "activate", "use", "trigger", "counterattack", "consume", "extend",
              "detonate", "ignore", "penetrate", "absorb", "silence", "provoke", "burn", "poison",
              "seal", "restrict", "immobilize", "detain", "remove", "adopt", "sacrifice",
              "resurrect", "double", "receive", "acquire", "transform", "restore", "summon",
              "bleed", "curse", "bomb", "target", "enhance", "defeat", "beguile", "change",
              "maintain", "freeze", "bind", "return", "adopt", "place", "share", "nullify",
              "suffer", "become", "reflect", "enter", "lure", "lower", "raise", "trap", "add",
              "repeat", "cause"):
    _verb(_word)
_verb("dispel", ing="dispelling", ed="dispelled")
_verb("stun", ing="stunning", ed="stunned")
_verb("transfer", ing="transferring", ed="transferred")
_verb("deal", ed="dealt")
_verb("steal", ed="stolen")
_verb("make", ed="made")
_verb("put", ing="putting", ed="put_")
_verb("reset", ing="resetting", ed="reset_")
_verb("take", ed="taken")
_verb("plant")
_verb("evade")
_verb("cannot buff")
_verb("nullify", s="nullifies", ing="nullifying", ed="nullified")
_verb("have", s="has", ed="had")

# Stats, longest names first where one begins like another.
STATS = {
    "attack": "Attack", "defense": "Defense", "speed": "Speed", "max health": "max Health",
    "health": "Health", "critical hit chance": "Critical Hit Chance",
    "critical hit damage": "Critical Hit Damage", "effectiveness": "Effectiveness",
    "effect resistance": "Effect Resistance", "dual attack chance": "Dual Attack Chance",
    "evasion": "Evasion", "hit chance": "Hit Chance",
    "critical hit resistance": "Critical Hit Resistance",
    "penetration resistance": "Penetration Resistance",
}
RESOURCES = {"focus": "Focus", "fighting spirit": "Fighting Spirit", "soul": "Soul",
             "souls": "Soul", "mana": "Mana"}

# What the texts call a debuff, and its name in the game.
DEBUFFS = {
    "stun": "Stun", "sleep": "Sleep", "silence": "Silence", "provoke": "Provoke", "fear": "Fear",
    "redirected provoke": "Redirected Provoke", "detain": "Detain", "immobilize": "Immobilize",
    "restrict": "Restrict", "seal": "Seal", "bind": "Bind", "curse": "Curse",
    "beguile": "Beguile", "collapse": "Collapse", "rupture": "Rupture", "block": "Block",
    "target": "Target", "burn": "Burn", "burns": "Burn", "bleed": "Bleed", "bleeding": "Bleed",
    "poison": "Poison", "poisoning": "Poison", "venom": "Venom", "bomb": "Bomb",
    "bombs": "Bomb", "laceration": "Laceration", "frostbite": "Frostbite",
    "unhealable": "Unhealable", "cannot buff": "Cannot Buff", "magic nail": "Magic Nail",
    "stigma": "Stigma", "erosion": "Erosion", "fracture": "Fracture", "pilfer": "Pilfer",
    "death sentence": "Death Sentence", "class debuff": "Class Debuff", "trauma": "Trauma",
    "barrier inversion": "Barrier Inversion", "vampiric touch": "Vampiric Touch",
    "extinction": "Extinction", "omen": "Omen", "freeze": "Freeze",
    "random debuff": "Random Debuff", "random debuffs": "Random Debuff",
    "unable to be buffed": "Cannot Buff", "unable to be healed": "Unhealable",
}
# Buffs that are named by a word of their own; others are kept as the text names them.
BUFFS = {
    "stealth": "Stealth", "immunity": "Immunity", "vigor": "Vigor", "immortality": "Immortality",
    "invincibility": "Invincibility", "rage": "Rage", "skill nullifier": "Skill Nullifier",
    "indomitable": "Indomitable", "perception": "Perception", "escort": "Escort",
    "continuous healing": "Continuous Healing", "swift attack": "Swift Attack",
    "vampirism": "Vampirism", "counterattack": "Counterattack", "revive": "Revive",
    "damage limit": "Damage Limit", "reflect": "Reflect", "random buff": "Random Buff",
    "skill effect nullifier": "Skill Effect Nullifier", "mind's eye": "Mind's Eye",
    "weakness shared": "Weakness Shared", "cascade": "Cascade", "torrent": "Torrent",
    "multilayer barrier": "Multilayer Barrier", "mana field": "Mana Field",
    "offense mission": "Offense Mission", "defense mission": "Defense Mission",
    "daydream": "Daydream", "enhanced dual attack": "Enhanced Dual Attack", "loveliness": "Loveliness", "possession": "Possession",
}

NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "all": -1,
           "any": -1}

Names = dict[str, list[tuple[tuple[str, ...], str]]]


def by_first_word(names: dict[str, str]) -> Names:
    """The names under their first word, the longest first, so that the reader finds them fast."""
    found: Names = {}
    for name, meaning in names.items():
        words = tuple(name.split())
        found.setdefault(words[0], []).append((words, meaning))
    for entries in found.values():
        entries.sort(key=lambda entry: -len(entry[0]))
    return found


DEBUFF_NAMES, BUFF_NAMES = by_first_word(DEBUFFS), by_first_word(BUFFS)
STAT_NAMES, RESOURCE_NAMES = by_first_word(STATS), by_first_word(RESOURCES)

# What can be raised or lowered. The value names the rule for it, and what it is about.
MEASURES = by_first_word({
    **{name: "stat:" + meaning for name, meaning in STATS.items()},
    "combat readiness": "cr", "damage dealt": "stat:damage dealt",
    "effect chance": "chance", "skill cooldown": "cooldown", "skill cooldowns": "cooldown",
    "cooldown": "cooldown", "cooldowns": "cooldown", "all skill cooldowns": "cooldown",
    "buff duration": "buffs", "buff durations": "buffs", "duration of buffs": "buffs",
    "debuff duration": "debuffs", "debuff durations": "debuffs", "durations of debuffs": "debuffs",
    
    "duration of debuffs": "debuffs", "damage suffered": "suffered",
    "damage received": "suffered", "damage suffered from a critical hit": "suffered:critical hits",
    "burn damage suffered": "suffered:burn", "defense penetration of this skill": "penetration",
    "defense penetration": "penetration", "penetration rate": "penetration",
    "barrier strength": "grows:barrier", "additional damage": "grows:additional damage",
    "amount recovered": "grows:healing", "healing": "grows:healing",
    "severity of injuries": "grows:injuries", "fixed damage": "grows:fixed damage",
    "damage": "stat:damage dealt", "evasion chance": "stat:Evasion",
    "chance of dual attack": "stat:Dual Attack Chance",
    "soulburn consumption": "cost:Soulburn cost"})

# Words that belong to an effect. Where one of them stands, nothing is mere colour.
EFFECTIVE = (frozenset(
    word for word, (plain, _) in VERBS.items() if plain not in {
        "attack", "use", "make", "put", "take", "place", "return", "change", "become", "enter",
        "share", "have", "summon", "burn", "target", "bomb", "add", "seal", "bind", "freeze",
        "poison", "silence", "trap", "plant", "cause", "raise", "lower", "curse", "enhance", "defeat",
        "transform"}
) - {"healing"}) | frozenset({
    "buff", "buffs", "debuff", "debuffs", "chance", "cooldown", "cooldowns", "turn", "turns",
    "duration", "barrier", "immunity", "readiness", "health", "effect", "effects", "resistance",
    "penetration", "counterattack", "cannot", "not", "when", "if", "soul", "focus",
    "immortality", "invincibility", "stealth", "additional", "extra", "dual", "fixed", "injuries",
    "damage", "skill", "skills", "proportional", "ally", "allies", "dead", "immune",
    "unhealable", "unable", "nullifier", "instead"})
ADVERBS = frozenset({
    "strongly", "swiftly", "rapidly", "fiercely", "greatly", "silently", "quickly", "repeatedly",
    "simultaneously", "continuously", "violently", "powerfully", "mercilessly", "instantly",
    "immediately", "consecutively", "indiscriminately", "also", "then", "additionally"})
# How the texts say "attacks" in other words. It counts only with an enemy named beside it.
HITS = frozenset({
    "punches", "strikes", "shoots", "slashes", "slash", "stabs", "hammers", "claws", "cuts",
    "ambushes", "knocks", "pierces", "throws", "fires", "hits", "smashes", "swings", "kicks",
    "delivers", "knees", "leaping", "dashes", "runs", "sweeps", "flies", "slams", "brutally", "batters", "mows", "shoves", "jumps", "leaps", "soars",
    "approaches", "overpowers", "launches", "dives", "casts", "drops", "dazzles", "exhales",
    "drives", "accidentally", "nimbly", "descends"})
# How the texts dress up a skill without naming an effect. What follows still has to be read.
FLOURISHES = frozenset({
    "releases", "encourages", "covers", "corrects", "calls", "summons", "buffs", "summon", "unleashes",
    "hacks", "confirms", "supports", "utilizes", "reaffirms", "provides", "boosts", "blesses",
    "gives", "cheers", "emits", "fixes", "envelops", "distracts", "selects", "creates",
    "concentrates", "commands", "collects", "crosses", "draws", "explodes", "invigorates",
    "injects", "opens", "radiates", "raises", "recites", "shouts", "whips", "wiggles", "swears",
    "traps", "lures", "stops", "hosts", "entertains", "strengthens", "takes", "fabricates",
    "analyzes", "amplifies", "reconstructs", "manifests", "flies", "gets", "spreads", "roars", "uses", "using", "trapping", "becomes", "launch", "spills"})
# Colour at the start of a sentence, which does nothing by itself.
COLOUR = frozenset({"with", "through", "by", "in", "without"})
