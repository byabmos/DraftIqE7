"""Awakening bonuses by class and zodiac sign: a game rule, not data per hero.

Table from EpicSevenBuilds (MIT License, Copyright (c) 2026 Takasss). Checked
against published level 60 stats for all 394 heroes on 2026-12-23: 359 match
exactly, and the other 35 only exceed it, as skills with permanent bonuses would.
"""

# The third step improves a skill instead. Steps 4 to 6 give twice the value.
VALUES = {
    "att_rate": 0.03, "max_hp_rate": 0.03, "def_rate": 0.03, "speed": 2,
    "cri": 0.04, "cri_dmg": 0.05, "acc": 0.06, "res": 0.06,
}
_NONE = None
TABLE: dict[str, dict[str, tuple[str | None, ...]]] = {
    "warrior": {
        "ram": ("def_rate", "max_hp_rate", _NONE, "speed", "def_rate", "max_hp_rate"),
        "bull": ("att_rate", "cri_dmg", _NONE, "cri", "att_rate", "cri_dmg"),
        "crab": ("max_hp_rate", "def_rate", _NONE, "max_hp_rate", "max_hp_rate", "def_rate"),
        "lion": ("att_rate", "att_rate", _NONE, "cri", "att_rate", "att_rate"),
        "maiden": ("acc", "cri", _NONE, "speed", "acc", "cri"),
        "scales": ("att_rate", "max_hp_rate", _NONE, "def_rate", "att_rate", "max_hp_rate"),
        "scorpion": ("max_hp_rate", "att_rate", _NONE, "def_rate", "max_hp_rate", "att_rate"),
        "archer": ("att_rate", "cri", _NONE, "speed", "att_rate", "cri"),
        "goat": ("max_hp_rate", "max_hp_rate", _NONE, "def_rate", "max_hp_rate", "max_hp_rate"),
        "waterbearer": ("acc", "speed", _NONE, "max_hp_rate", "acc", "speed"),
        "fish": ("def_rate", "res", _NONE, "res", "def_rate", "res"),
    },
    "knight": {
        "ram": ("max_hp_rate", "acc", _NONE, "speed", "max_hp_rate", "acc"),
        "bull": ("att_rate", "att_rate", _NONE, "max_hp_rate", "att_rate", "att_rate"),
        "twins": ("speed", "cri", _NONE, "att_rate", "speed", "cri"),
        "crab": ("max_hp_rate", "def_rate", _NONE, "max_hp_rate", "max_hp_rate", "def_rate"),
        "lion": ("att_rate", "att_rate", _NONE, "cri", "att_rate", "att_rate"),
        "scales": ("max_hp_rate", "def_rate", _NONE, "res", "max_hp_rate", "def_rate"),
        "scorpion": ("max_hp_rate", "max_hp_rate", _NONE, "att_rate", "max_hp_rate", "max_hp_rate"),
        "archer": ("max_hp_rate", "speed", _NONE, "def_rate", "max_hp_rate", "speed"),
        "goat": ("def_rate", "res", _NONE, "def_rate", "def_rate", "res"),
        "waterbearer": ("def_rate", "max_hp_rate", _NONE, "cri", "def_rate", "max_hp_rate"),
        "fish": ("def_rate", "res", _NONE, "max_hp_rate", "def_rate", "res"),
    },
    "assassin": {
        "ram": ("att_rate", "speed", _NONE, "cri", "att_rate", "speed"),
        "bull": ("att_rate", "att_rate", _NONE, "speed", "att_rate", "att_rate"),
        "twins": ("att_rate", "cri", _NONE, "acc", "att_rate", "cri"),
        "crab": ("max_hp_rate", "max_hp_rate", _NONE, "att_rate", "max_hp_rate", "max_hp_rate"),
        "lion": ("att_rate", "att_rate", _NONE, "cri", "att_rate", "att_rate"),
        "maiden": ("max_hp_rate", "acc", _NONE, "speed", "max_hp_rate", "acc"),
        "scales": ("att_rate", "cri_dmg", _NONE, "speed", "att_rate", "cri_dmg"),
        "scorpion": ("att_rate", "max_hp_rate", _NONE, "cri", "att_rate", "max_hp_rate"),
        "archer": ("att_rate", "cri", _NONE, "speed", "att_rate", "cri"),
        "goat": ("acc", "speed", _NONE, "acc", "acc", "speed"),
        "waterbearer": ("speed", "cri", _NONE, "cri", "speed", "cri"),
        "fish": ("acc", "cri", _NONE, "speed", "acc", "cri"),
    },
    "ranger": {
        "bull": ("att_rate", "att_rate", _NONE, "cri", "att_rate", "att_rate"),
        "twins": ("acc", "att_rate", _NONE, "att_rate", "acc", "att_rate"),
        "lion": ("att_rate", "max_hp_rate", _NONE, "cri", "att_rate", "max_hp_rate"),
        "maiden": ("att_rate", "att_rate", _NONE, "speed", "att_rate", "att_rate"),
        "scales": ("cri", "att_rate", _NONE, "cri_dmg", "cri", "att_rate"),
        "scorpion": ("att_rate", "cri", _NONE, "max_hp_rate", "att_rate", "cri"),
        "archer": ("speed", "speed", _NONE, "att_rate", "speed", "speed"),
        "goat": ("speed", "acc", _NONE, "acc", "speed", "acc"),
        "waterbearer": ("att_rate", "cri", _NONE, "speed", "att_rate", "cri"),
        "fish": ("def_rate", "max_hp_rate", _NONE, "speed", "def_rate", "max_hp_rate"),
    },
    "mage": {
        "ram": ("acc", "cri", _NONE, "att_rate", "acc", "cri"),
        "bull": ("res", "acc", _NONE, "speed", "res", "acc"),
        "twins": ("att_rate", "acc", _NONE, "acc", "att_rate", "acc"),
        "crab": ("att_rate", "att_rate", _NONE, "cri", "att_rate", "att_rate"),
        "lion": ("att_rate", "att_rate", _NONE, "cri", "att_rate", "att_rate"),
        "maiden": ("att_rate", "speed", _NONE, "cri", "att_rate", "speed"),
        "scales": ("max_hp_rate", "max_hp_rate", _NONE, "speed", "max_hp_rate", "max_hp_rate"),
        "scorpion": ("cri", "att_rate", _NONE, "cri_dmg", "cri", "att_rate"),
        "archer": ("att_rate", "cri", _NONE, "speed", "att_rate", "cri"),
        "waterbearer": ("att_rate", "acc", _NONE, "max_hp_rate", "att_rate", "acc"),
        "fish": ("speed", "max_hp_rate", _NONE, "speed", "speed", "max_hp_rate"),
    },
    "manauser": {
        "bull": ("speed", "res", _NONE, "res", "speed", "res"),
        "twins": ("res", "max_hp_rate", _NONE, "res", "res", "max_hp_rate"),
        "crab": ("max_hp_rate", "max_hp_rate", _NONE, "def_rate", "max_hp_rate", "max_hp_rate"),
        "maiden": ("speed", "acc", _NONE, "def_rate", "speed", "acc"),
        "scales": ("max_hp_rate", "speed", _NONE, "def_rate", "max_hp_rate", "speed"),
        "scorpion": ("acc", "max_hp_rate", _NONE, "acc", "acc", "max_hp_rate"),
        "archer": ("speed", "res", _NONE, "acc", "speed", "res"),
        "waterbearer": ("att_rate", "speed", _NONE, "att_rate", "att_rate", "speed"),
        "fish": ("max_hp_rate", "def_rate", _NONE, "res", "max_hp_rate", "def_rate"),
    },
}
