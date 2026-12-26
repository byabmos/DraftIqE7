"""Rules of skills that no text of the publisher settles, for whoever has seen them in a battle.

Found by going through every skill text (2026-12-26), one thing in each question. A hero is
written as {hero ID} and gets the name of the hero data; a question about a hero that is not
there is left out. Nothing of what the matches say stands here: it would lead the answer.
"""

DONT_KNOW = "I don't know"
YES_NO = ("Yes", "No", DONT_KNOW)

FUMYR, MORT, DARK_CORVUS, AUBE = "e7:c5147", "e7:c1104", "e7:c2012", "e7:c5190"
RHIANNA, BYBLIS, BOSS_ARUNKA, NOTOS = "e7:c2185", "e7:c5154", "e7:c2124", "e7:c2181"
YUFINE, PSYCHE, HECATE, SCALES = "e7:c7016", "e7:c2188", "e7:c1178", "e7:c6005"
SALOME, POLITIS, LISETTE = "e7:c2184", "e7:c5112", "e7:c2186"

# (id, text, answers, hint). The first ones matter in most drafts of today.
RULES: tuple[tuple[str, str, tuple[str, ...], str], ...] = (
    ("detain-mort", "Does the detain of {e7:c5147} work on {e7:c1104}, who is immune to debuffs "
     "that prevent movement?", YES_NO, "Have you seen it?"),
    ("detain-dark-corvus", "Does the detain of {e7:c5147} work on {e7:c2012}?", YES_NO,
     "Have you seen it?"),
    ("detain-how-long", "How long does the detain of {e7:c5147} hold?",
     ("A number of turns", "As long as the caster lives", DONT_KNOW), "How many turns?"),
    ("next-in-front", "The hero in front has fallen. Who counts as the foremost then?",
     ("Top", "Bottom", "Back", DONT_KNOW), "With which skill did you see it?"),
    ("arunka-block", "Does Ferocious Stand of {e7:c2124} protect her allies while she has Block?",
     YES_NO, "Have you seen it?"),
    ("arunka-sanctuary", "Does Ferocious Stand of {e7:c2124} end in the Sanctuary of Battle of "
     "{e7:c2181}?", YES_NO, "Have you seen it?"),
    ("arunka-detain", "Does Ferocious Stand end when {e7:c2124} is detained?", YES_NO,
     "Have you seen it?"),
    ("notos-detain", "Does the Sanctuary of Battle of {e7:c2181} stop detain?", YES_NO,
     "Have you seen it?"),
    ("aube-target", "Can {e7:c5190} be chosen as a target while she has Concealment and others of "
     "her team live?", YES_NO, "What about attacks on all?"),
    ("rhianna-afterdream", "What does One Butterfly's Afterdream of {e7:c2185} do?", (DONT_KNOW,),
     "What changes once it is there?"),
    ("byblis-fragrance", "What does the lingering fragrance of {e7:c5154} do for an ally?",
     (DONT_KNOW,), "In a few words"),
    ("yufine-spirit", "One attack hits all allies of {e7:c7016}. How often does she pay 10 "
     "Fighting Spirit?", ("Once", "For each hero who is hit", DONT_KNOW), "Have you seen it?"),
    ("psyche-soul", "Whose Soul does {e7:c2188} turn into Mana?",
     ("Only the enemy's", "That of both teams", DONT_KNOW), "Have you seen it?"),
    ("offering-hecate", "Does Offering still keep somebody alive while {e7:c1178} fights?", YES_NO,
     "Have you seen it?"),
    ("offering-herself", "{e7:c6005} stands in front. Who gets Offering?",
     ("She herself", "The next ally", "Nobody", DONT_KNOW), "Have you seen it?"),
    ("salome-whom", "Whom can {e7:c2184} clone?",
     ("Allies and enemies", "Only allies", "Only enemies", DONT_KNOW), "Whom do you clone?"),
    ("salome-skills", "{e7:c2184} has cloned somebody. Which of the hero's skills can she use?",
     ("All, at once", "All, with their cooldown", "Not the passive", DONT_KNOW),
     "Have you seen it?"),
    ("politis-offense", "What completes the offense mission of {e7:c5112}?", (DONT_KNOW,),
     "What has to happen, and how often?"),
    ("politis-defense", "What completes the defense mission of {e7:c5112}?", (DONT_KNOW,),
     "What has to happen, and how often?"),
    ("lisette-extinction", "Can {e7:c2186} bring back somebody who was killed with Extinction?",
     YES_NO, "Have you seen it?"),
    ("focus-full", "Is Focus full at 5 for every hero who has it?", YES_NO, "Who needs another "
     "number?"),
    ("auto-element", "Does Auto choose its target by element first?", YES_NO,
     "What does it look at?"),
    ("same-speed", "Two heroes have exactly the same Speed. Who moves first?",
     ("The team with the first pick", "It is chance", DONT_KNOW), "How do you know?"),
    ("battle-frenzy", "When does Battle Frenzy begin in World Arena?", (DONT_KNOW,),
     "At which turn, as far as you know?"),
    ("warfare-both", "Does a Warfare Rule hold for both teams?", YES_NO, "How do you know?"),
    ("soul-start", "How much Soul does a team have at the start in World Arena?", (DONT_KNOW,),
     "A number, if you remember it"),
    ("soul-most", "How much Soul can a team hold at most?", (DONT_KNOW,),
     "A number, if you remember it"),
)
