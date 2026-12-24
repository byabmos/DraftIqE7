"""Ten drafts the owner entered on 2026-12-23 to see how the app treats illegal steps.

The turns and repeated heroes are as entered; the heroes are replaced by invented ones.
"""

from draftiqe7.draft.state import Action, Draft, Kind, Side

MINE, THEIRS = Side.MINE, Side.THEIRS
HEROES = 34  # numbers used below run from 1 to this

# Who picks first; my two pre-bans and theirs; the picks in turn; my final ban and theirs.
_ENTERED = [
    (MINE, [28, 7, 6, 2],
     [27, 11, 14, 16, 14, 24, 19, 7, 13, 8], [8, 16]),
    (MINE, [9, 30, 4, 2],
     [29, 8, 6, 1, 19, 26, 14, 8, 12, 24], [24, 8]),
    (THEIRS, [32, 19, 15, 17],
     [11, 10, 13, 6, 8, 7, 20, 13, 4, 15], [13, 13]),
    (MINE, [34, 13, 10, 6],
     [3, 4, 17, 16, 20, 15, 9, 8, 9, 14], [17, 20]),
    (MINE, [14, 15, 14, 15],
     [14, 16, 17, 15, 16, 18, 19, 17, 18, 20], [19, 15]),
    (MINE, [33, 20, 20, 21],
     [20, 22, 23, 21, 22, 14, 15, 18, 19, 25], [14, 21]),
    (MINE, [2, 6, 10, 9],
     [9, 13, 14, 6, 13, 21, 16, 12, 11, 18], [21, 13]),
    (MINE, [34, 18, 18, 19],
     [18, 20, 21, 19, 20, 22, 23, 21, 22, 24], [20, 22]),
    (MINE, [31, 13, 13, 14],
     [13, 15, 16, 14, 7, 17, 18, 16, 17, 19], [17, 7]),
    (MINE, [5, 11, 12, 13],
     [14, 23, 19, 10, 11, 22, 7, 6, 7, 15], [19, 6]),
]


def steps(number: int) -> tuple[Side, list[Action]]:
    first, pre_bans, picks, final_bans = _ENTERED[number]
    turns = [first if place in (0, 3, 4, 7, 8) else first.other for place in range(10)]
    entered = [
        *zip([Kind.PRE_BAN] * 4, (MINE, MINE, THEIRS, THEIRS), pre_bans, strict=True),
        *zip([Kind.PICK] * 10, turns, picks, strict=True),
        *zip([Kind.FINAL_BAN] * 2, (MINE, THEIRS), final_bans, strict=True)]
    return first, [Action(kind, side, f"sample:{hero}") for kind, side, hero in entered]


def whole(number: int, rules) -> Draft:
    first, actions = steps(number)
    draft = Draft(rules, first)
    for action in actions:
        draft = draft.add(action)
    return draft


ALL = range(len(_ENTERED))
