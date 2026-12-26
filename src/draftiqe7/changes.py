"""What changed in every version: the one list behind the patch notes and About.

For a new version put a `Patch` at the top, in words a player understands at once: no words
of programmers, no line longer than LONGEST. The older ones are never rewritten; what was
said stays said. tests/test_patch_notes.py fails when the present version has no entry. The
steps the tester's tour shows for a version stand in ui/tour_steps.py.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

LONGEST = 110  # characters of a line
MONTHS = ("January February March April May June July August September October November "
          "December").split()  # whatever language Windows speaks
NEW, FIXED, BETTER = "New", "Fixed", "Better"


@dataclass(frozen=True)
class Patch:
    version: str
    day: date
    about: str = ""  # one sentence what this version is about
    new: tuple[str, ...] = ()
    fixed: tuple[str, ...] = ()
    better: tuple[str, ...] = ()  # small things that make it nicer to use

    @property
    def groups(self) -> Iterator[tuple[str, tuple[str, ...]]]:
        """Those with something in them, in the order they are shown."""
        for name, lines in ((NEW, self.new), (FIXED, self.fixed), (BETTER, self.better)):
            if lines:
                yield name, lines

    @property
    def when(self) -> str:
        return f"{self.day.day} {MONTHS[self.day.month - 1]} {self.day.year}"


CHANGES = (
    Patch(
        "0.12.3", date(2026, 12, 26), "Your friends can join in.",
        new=(
            "Patch notes open by themselves after every update.",
            "A tester version with a tour over the whole app and a practice draft.",
            "Go your own way, and tell the app why: short questions after a draft.",
        ),
        fixed=(
            "A finished draft stays in My drafts, even if you tap Undo back to the start.",
            "No more false warning when the first heroes arrive while a guide is open.",
        )),
    Patch(
        "0.12.2", date(2026, 12, 26), "Show me what went wrong.",
        new=(
            "\"Report this draft\" makes one file with every suggestion and its reasons, places "
            "and the plan.",
            "It also works the day after.",
        ),
        better=(
            "You see everything in a report before you save it, and can take parts out.",
        )),
    Patch(
        "0.12.1", date(2026, 12, 26), "The app thinks a draft through to its end.",
        new=(
            "Every suggestion is played on to the end: what they can still pick, whom they ban, "
            "who is left.",
            "Who acts right after whom, on both sides.",
            "Usual builds and speeds of enemies in your league.",
            "Arena: put the defenders at their places and get a team for Auto.",
        ),
        fixed=(
            "Your key hero stays out of front against skills that hit there: Notos against Eye of "
            "the Abyss Fumyr.",
            "Outdated skill texts: every hero now counts as maxed and awakened.",
            "The hero list shows every hero again when sorted and filtered.",
            "The first pick warns when its strongest answer is still open.",
        ),
        better=(
            "The plan no longer contradicts itself.",
            "Close choices are called close.",
        )),
    Patch(
        "0.12.0", date(2026, 12, 25),
        new=(
            "World Arena, Arena, Mock Battle and Practice start from one gold button.",
            "Arena: a team against any defense, a defense of your own, and your results.",
            "A startup guide with a practice draft against an invented opponent.",
            "News from the publisher's notices, the hour of the figures, and common nicknames.",
        ),
        better=(
            "A calm new face: Home, Heroes, Meta and Settings, and larger text everywhere.",
            "A match takes the whole window. Leave keeps it, and Home leads back to it.",
            "Heroes as pictures with their gear. Meta answers who beats a hero, yours first.",
        )),
    Patch(
        "0.11.1", date(2026, 12, 25),
        better=(
            "Skills and passives of both teams count for every pick and final ban.",
            "Ban Protection goes to the hero your team rests on, and the app says why.",
        )),
    Patch(
        "0.11.0", date(2026, 12, 25),
        new=(
            "Warfare Rules: from Champion on the match begins with its rule, and the advice "
            "follows it.",
            "Mock Battle with all Battle Rules: Standard, Round Mode, Lunatic Draft, Draft Mode "
            "and No Duplicate Classes.",
            "After the bans: Team Formation and how to play it.",
        ),
        better=(
            "Your playstyle leads pre-bans, picks and bans, and the opponent's is guessed.",
            "A reason under every hero, element and class beside the search, answers for a win.",
            "Three steps to set up, speed in the roster, and what changed after an import.",
        )),
    Patch(
        "0.10.0", date(2026, 12, 25),
        new=(
            "Live mode: one step at a time, one tap for each hero, and a clear \"Ban this\".",
        ),
        better=(
            "Advice for the whole team from the first pick, and never an empty list on your turn.",
            "The playstyle counts for picks and pre-bans, and the best hero to protect goes "
            "third.",
            "The import sets readiness and speeds from the gear. It can repair an earlier import.",
        )),
    Patch(
        "0.9.2", date(2026, 12, 24),
        new=(
            "New versions can be taken from a folder you name, once the owner has set up a key.",
        ),
        better=(
            "Windows fit down to 640 wide, with every suggestion in view where it is high enough.",
        )),
    Patch(
        "0.9.1", date(2026, 12, 24),
        fixed=(
            "Upright monitors at 125% and half windows show everything.",
        ),
        better=(
            "Resizing, changing pages and animations are much smoother.",
        )),
    Patch(
        "0.9.0", date(2026, 12, 24),
        new=(
            "Suggestions judge what a pick adds to the whole team, and who hurts yours.",
            "Skill texts follow the publisher's balance notices.",
            "Nicknames, initials and suggestions by keyboard in a live draft.",
            "Profiles with a roster, gear readiness, speed and playstyles.",
            "Hero data and pictures collected and kept current by the app itself.",
            "Live draft entry with the confirmed rules, results, notes and history.",
            "A library of counters and synergies that count only once you approve them.",
            "Current RTA statistics with their date and whose matches they cover.",
            "Explained pick and ban advice from your own ready heroes.",
            "Import of a Fribbels Optimizer file (tried with one real file).",
            "Backup and restore, first steps, your own pictures and this page.",
        )),
)


def number(version: str | None) -> tuple[int, ...]:
    """To compare versions. What cannot be read counts as older than everything."""
    try:
        return tuple(int(part) for part in (version or "").split("."))
    except ValueError:
        return ()


def since(seen: str | None, now: str) -> tuple[Patch, ...]:
    """What came after the version seen last, the newest first. Which one that was is not
    known on a PC that never noted it; then only the present version is new for sure."""
    return tuple(patch for patch in CHANGES if number(patch.version) <= number(now)
                 and (patch.version == now if not number(seen)
                      else number(patch.version) > number(seen)))
