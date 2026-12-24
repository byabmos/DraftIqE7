"""The coach: one question, one answer, always the same for the same situation."""

from collections.abc import Iterable, Mapping
from dataclasses import replace

from draftiqe7.coach.bans import BanJudge
from draftiqe7.coach.enemies import Enemies
from draftiqe7.coach.evidence import Library, Observations
from draftiqe7.coach.model import Advice, Gap, Go, Note, Situation, Suggestion
from draftiqe7.coach.picks import PickJudge
from draftiqe7.coach.review import review
from draftiqe7.coach.roles import RoleReader
from draftiqe7.coach.shape import SEEN, Roles, missing, weaknesses
from draftiqe7.coach.table import Table
from draftiqe7.draft.choices import Target, next_target
from draftiqe7.draft.state import Kind, Side
from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.roster import RosterEntry, is_eligible
from draftiqe7.stats.book import Age, StatsBook

SUGGESTIONS = 5
NOT_CONSIDERED = ("Not considered: Warfare Rules, Support Heroes and heroes banned for the season. "
                  "The app does not know them.")
MINE, THEIRS = Side.MINE, Side.THEIRS


class Coach:
    """Prepared once for the installed data; ask it again after every change."""

    def __init__(self, catalog: HeroCatalog, book: KnowledgeBook | None = None,
                 stats: StatsBook | None = None) -> None:
        self._known = catalog.ids()
        self._names = {hero.id: hero.name for hero in catalog.heroes}
        self._reader = RoleReader(catalog)
        self.use_statistics(stats)
        self.use_book(book or KnowledgeBook())

    def use_book(self, book: KnowledgeBook) -> None:
        """After a decision in the review."""
        self.library = Library(book)
        self.roles = Roles(self._reader, self.library)

    def use_statistics(self, stats: StatsBook | None) -> None:
        """After an update, or when the figures were read again."""
        self.stats = stats
        self._seen: dict[str | None, Observations] = {}

    def _observations(self, group: str | None) -> Observations:
        if group not in self._seen:
            self._seen[group] = Observations(self.stats, group, self._names)
        return self._seen[group]

    # Asking

    def advise(self, situation: Situation) -> Advice:
        table = Table(situation, self._known)
        seen = self._observations(situation.group)
        enemies = Enemies(table, self.library, seen, self.roles)
        bans = BanJudge(table, self.library, seen)
        target = situation.target or next_target(situation.draft)
        ahead, suggestions, likely, nothing = False, (), (), None
        if target is None:
            title = "Your draft in review"
        elif target.place is not None:
            title = "Correcting an earlier step"
        else:
            mine = target.side is MINE
            if target.kind is Kind.PRE_BAN:
                title = "Whom to pre-ban" if mine else "What they may pre-ban"
                likely = bans.likely_pre_bans()
                if mine:
                    suggestions = self._best(bans.pre_bans(sorted(self._known)), seen)
            elif target.kind is Kind.PICK:
                ahead = not mine and table.places[MINE] > 0
                title = ("Whom to pick" if mine else "Ahead: your next pick" if ahead
                         else "Their last pick")
                if mine or ahead:
                    suggestions = self._picks(table, seen, ahead)
                likely = enemies.replies()
            else:
                title = "Whom to ban" if mine else "Whom they may ban"
                if mine:
                    suggestions = self._best(bans.final_bans(MINE), seen)
                likely = bans.likely_final_bans()
            if not suggestions and (mine or ahead):
                nothing = self._nothing(table, seen, target)
        return Advice(
            target, title, ahead, suggestions, nothing, likely, enemies.threats(),
            self._gaps(table),
            weaknesses(table.pool, self.roles, self.library, seen, seen.popular(SEEN), self._names),
            review(enemies, bans) if target is None else (),
            self._proposals(table, target), self._notes(table, seen, target))

    def about(self, situation: Situation, hero: str) -> tuple[Suggestion, str]:
        """Why a hero does or does not suit now, and what keeps it from being suggested."""
        table = Table(situation, self._known)
        judge = PickJudge(table, self.library, self._observations(situation.group), self.roles)
        judged = judge.with_weakness(judge.judge(hero))
        entry = situation.roster.get(hero)
        if entry is None:
            return judged, "You do not own it."
        if entry.unavailable:
            return judged, "You marked it unavailable."
        if not is_eligible(entry, include_built=situation.include_built):
            return judged, "You have not marked it ready."
        if not table.free(MINE, hero):
            return judged, "It can no longer be picked."
        return judged, "" if judged.supported else "Nothing on record speaks for it here."

    # Suggestions

    def _picks(self, table: Table, seen: Observations, ahead: bool) -> tuple[Suggestion, ...]:
        """The one check of who may be suggested comes first; only then is anyone judged."""
        heroes = ([hero for hero in sorted(table.pool) if table.free(MINE, hero)] if ahead
                  else table.pickable())
        judge = PickJudge(table, self.library, seen, self.roles)
        best = self._best(map(judge.judge, heroes), seen, table.situation.roster)
        return tuple(map(judge.with_weakness, best))

    def _best(self, judged: Iterable[Suggestion], seen: Observations,
              roster: Mapping[str, RosterEntry] | None = None) -> tuple[Suggestion, ...]:
        """The best with evidence. Readiness and popularity only decide between equals."""
        def place(s: Suggestion) -> tuple:
            built_only = roster is not None and not is_eligible(roster[s.hero])
            return (tuple(-part for part in s.order), built_only, -seen.popularity(s.hero),
                    self._names.get(s.hero, ""), s.hero)

        found = sorted((s for s in judged if s.supported), key=place)
        return tuple(replace(s, alternatives=_others_like(s, found)) for s in found[:SUGGESTIONS])

    def _nothing(self, table: Table, seen: Observations, target: Target) -> Note:
        """Why there is no suggestion, starting with what the player can change."""
        if not table.pool and target.kind is not Kind.FINAL_BAN:
            return Note("None of your heroes is marked Ready, so nobody can be suggested. Set your "
                        "heroes in Roster.", Go.ROSTER)
        if target.kind is Kind.PICK and not any(table.free(MINE, hero) for hero in table.pool):
            return Note("None of your ready heroes is still free.", Go.ROSTER)
        if not self.library.size and not seen.pairings:
            return Note("No counter or synergy is reviewed yet, and no counted pairings are in "
                        "use. Without evidence nothing is suggested, and nothing is made up. "
                        "Review entries in the Library to get suggestions.", Go.REVIEW)
        return Note("Nothing that was reviewed or clearly observed speaks for a hero here. No "
                    "suggestion is better than a guess.",
                    None if self.library.size else Go.REVIEW)

    # What goes with them

    def _gaps(self, table: Table) -> tuple[Gap, ...]:
        mine = table.draft.lineup(MINE)
        if len(mine) < 2 or not table.places[MINE]:
            return ()
        free = [hero for hero in sorted(table.pool, key=lambda h: self._names[h])
                if table.free(MINE, hero)]
        return tuple(Gap(need.name, need.roles, tuple(
            hero for hero in free if self.roles.set(hero) & set(need.roles)))
            for need in missing(mine, self.roles))

    def _proposals(self, table: Table, target: Target | None) -> tuple[str, ...]:
        """Unreviewed entries that would matter here, shown apart. They change no place."""
        if target is None or target.kind is not Kind.PICK or target.place is not None:
            return ()
        around = {*table.picks[MINE], *table.picks[THEIRS]}
        found = {}
        for hero in sorted(table.pool):
            for item in self.library.waiting.get(hero, ()):
                if around & set(item.entry.named) and table.free(MINE, hero):
                    found[item.id] = item.entry.claim
        return tuple(found.values())[:3]

    def _notes(self, table: Table, seen: Observations, target: Target | None
               ) -> tuple[Note, ...]:
        size = self.library.size
        notes = [
            Note(f"Library: {size} reviewed {'entry' if size == 1 else 'entries'}." if size else
                 "Library: nothing is reviewed yet. Proposals wait in Library, Review.",
                 None if size else Go.REVIEW),
            _statistics_note(seen)]
        if self._second_is_protected(table, target):
            notes.append(Note("Of the two picks you make now, the second is your third pick. The "
                              "opponent cannot ban that one."))
        unlisted = [hero for hero in table.picks[MINE] + table.picks[THEIRS]
                    if hero not in self._known]
        if unlisted:
            notes.append(Note(f"Known by name only: {', '.join(map(seen.name, unlisted))}. The "
                              "advice cannot take them into account."))
        if not table.situation.playstyles:
            notes.append(Note("No playstyle is chosen, so none is considered."))
        return (*notes, Note(NOT_CONSIDERED))

    @staticmethod
    def _second_is_protected(table: Table, target: Target | None) -> bool:
        turn, place = table.draft.turn(), len(table.picks[MINE]) + 1
        protected = table.draft.rules["protected_picks"].value or []
        return (turn is not None and target == next_target(table.draft)
                and turn.kind is Kind.PICK and turn.side is MINE and turn.left == 2
                and place not in protected and place + 1 in protected)


def _statistics_note(seen: Observations) -> Note:
    if seen.group is None:
        return Note("Statistics: no league is chosen to compare with, so none are used. "
                    "Choose it under Statistics.", Go.STATISTICS)
    if seen.origin is None:
        return Note(f"Statistics: there are none for {seen.players} on this PC. Figures of others "
                    "do not stand in.", Go.STATISTICS)
    origin, age = seen.origin, seen.fresh
    text = f"Statistics: {seen.players}, {origin.season}, until {origin.until}. {age.text}."
    if not age.usable:
        return Note(f"{text} Not used, because they are not the present state of the game.",
                    Go.STATISTICS)
    if origin.battles is None:
        text += (" Number of battles unknown and no pairings published, so they support no "
                 "suggestion.")
    else:
        text += f" {origin.battles:,} matches."
    return Note(text, Go.STATISTICS if age.age is Age.OVERDUE else None)


def _others_like(chosen: Suggestion, ranked: list[Suggestion]) -> tuple[str, ...]:
    """Two others for the same purpose, or else the next best."""
    def about(suggestion: Suggestion) -> set[str]:
        return {hero for reason in suggestion.reasons if reason.points > 0
                for hero in reason.heroes}

    purpose = about(chosen)
    others = [s for s in ranked if s.hero != chosen.hero]
    same = [s.hero for s in others if about(s) & purpose]
    return tuple(dict.fromkeys((*same, *(s.hero for s in others))))[:2]
