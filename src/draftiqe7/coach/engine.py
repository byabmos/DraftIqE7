"""The coach: one question, one answer, always the same for the same situation."""

import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace

from draftiqe7.coach import entered
from draftiqe7.coach.ahead import CANDIDATES, Ahead
from draftiqe7.coach.bans import BanJudge
from draftiqe7.coach.builds import Builds
from draftiqe7.coach.check import Checker
from draftiqe7.coach.cover import Cover
from draftiqe7.coach.enemies import Enemies
from draftiqe7.coach.evidence import Library, Observations
from draftiqe7.coach.fight import Fight
from draftiqe7.coach.model import (
    EVIDENCE,
    Advice,
    Basis,
    Gap,
    Go,
    Note,
    Outlook,
    Plan,
    Situation,
    StyleGuess,
    Suggestion,
)
from draftiqe7.coach.picks import late_pick, third_in_turn
from draftiqe7.coach.ranking import Ranking
from draftiqe7.coach.review import review
from draftiqe7.coach.roles import RoleReader
from draftiqe7.coach.shape import SEEN, STYLE_NAMES, Roles, missing, weaknesses
from draftiqe7.coach.strength import Strength
from draftiqe7.coach.style import StyleReader
from draftiqe7.coach.table import Table
from draftiqe7.coach.warfare import WarfareEffects
from draftiqe7.draft.choices import Target, next_target
from draftiqe7.draft.state import Action, Draft, Kind, Side
from draftiqe7.draft.warfare import Shown
from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.models.rta_stats import TOP
from draftiqe7.roster import Playstyle, is_eligible
from draftiqe7.stats.book import Age, StatsBook

SUGGESTIONS = 5
REMEMBERED = 500  # steps whose reason is kept, so that it is worked out once
THIN = 2  # with a smaller lead than this it is a close call
OFTEN_MET = 110  # of whom it is worked out in quiet moments what they do to each other
SLIGHT = 1.0  # the same for bans once they are thought through, in points of win rate
BALANCED = 1  # what "Standard" adds at most to a hero who was thought through
NOT_CONSIDERED = ("Support Heroes and heroes banned for the season. The app does not know them.")
MINE, THEIRS = Side.MINE, Side.THEIRS


class Coach:
    """Prepared once for the installed data; ask it again after every change."""

    def __init__(self, catalog: HeroCatalog, book: KnowledgeBook | None = None,
                 stats: StatsBook | None = None) -> None:
        self._known = catalog.ids()
        self._catalog = catalog
        self._names = {hero.id: hero.name for hero in catalog.heroes}
        self._reader = RoleReader(catalog)
        self._ruled: dict[Shown, WarfareEffects] = {}
        self.use_statistics(stats)
        self.use_book(book or KnowledgeBook())

    def read_ahead(self, seconds: float) -> bool:
        """Get ready for the first question while nothing else is going on. False when done: the
        texts of all heroes, then what the often picked ones do to each other."""
        if self._reader.read_ahead(seconds):
            return True
        until = time.perf_counter() + seconds
        while time.perf_counter() < until:
            if self._ahead is None:
                self._ahead = self._meetings()
            if next(self._ahead, None) is None:
                return False
        return True

    def _meetings(self) -> Iterator[int]:
        """Works out two of those that are often met, against and beside each other, at a time."""
        seen = self._observations(TOP)
        strength = self._strength(TOP)
        often = seen.popular(OFTEN_MET) if seen.pairings else ()
        for number, one in enumerate(often, 1):
            for other in often[:number]:
                strength.gap(one, other)
                strength.pair(one, other)
                yield number

    def use_book(self, book: KnowledgeBook) -> None:
        """After a decision in the review."""
        self.library = Library(book)
        self.roles = Roles(self._reader, self.library)
        self._forget()

    def use_statistics(self, stats: StatsBook | None) -> None:
        """After an update, or when the figures were read again."""
        self.stats = stats
        self._seen: dict[str | None, Observations] = {}
        self._builds: dict[str | None, Builds] = {}
        self._forget()

    def _forget(self) -> None:
        """What was worked out from an older library or older figures."""
        self._styles: dict[str | None, StyleReader] = {}
        self._told: dict[tuple, str] = {}
        self._strengths: dict[str | None, Strength] = {}
        self._ahead: Iterator[int] | None = None

    def _observations(self, group: str | None) -> Observations:
        if group not in self._seen:
            self._seen[group] = Observations(self.stats, group, self._names)
        return self._seen[group]

    def _style_reader(self, group: str | None) -> StyleReader:
        if group not in self._styles:
            self._styles[group] = StyleReader(self.roles, self._observations(group), self._known)
        return self._styles[group]

    def _effects(self, rule: Shown | None) -> WarfareEffects | None:
        if rule and rule not in self._ruled:  # it reads all heroes, so only once for each rule
            self._ruled[rule] = WarfareEffects(rule, self._catalog, self._reader)
        return self._ruled[rule] if rule else None

    def _table(self, situation: Situation) -> Table:
        return Table(situation, self._known,
                     self._style_reader(situation.group).guess(situation.draft),
                     self._effects(situation.draft.warfare_rule),
                     self._usual_builds(situation.draft.league))

    def _usual_builds(self, league: str | None) -> Builds:
        """Those of the player's own league: the opponents come from there, whoever's matches
        the rest of the advice uses."""
        if league not in self._builds:
            self._builds[league] = Builds(self.stats, league,
                                          lambda hero: self._names.get(hero, hero))
        return self._builds[league]

    # Asking

    def advise(self, situation: Situation) -> Advice:
        table = self._table(situation)
        seen, roles = self._observations(situation.group), self.roles
        enemies = Enemies(table, self.library, seen, roles)
        bans = BanJudge(table, self.library, seen, roles)
        target = situation.target or next_target(situation.draft)
        checker, caution = Checker(seen, seen.name), None
        ahead, suggestions, likely, nothing = False, (), (), None
        third, third_why = None, ""
        if target is None:
            title = "Your draft in review"
        elif target.place is not None:
            title = "Correcting an earlier step"
        else:
            mine = target.side is MINE
            blocked = target.kind is Kind.PICK and mine and not table.my_turn()
            if target.kind is Kind.PRE_BAN:
                title = "Whom to pre-ban" if mine else "What they may pre-ban"
                likely = bans.likely_pre_bans()
                if mine:
                    suggestions = self._bans(bans, target.kind)
                    if left := bans.left_to_them(suggestions):
                        caution = Note(f"{seen.name(left[0])} is pre-banned in {left[1]:.0%} of "
                                       "the matches, so the other side probably does it. If you "
                                       "do not count on that, ban it yourself.")
            elif target.kind is Kind.PICK:
                ahead = (blocked or not mine) and table.places[MINE] > 0
                title = ("Ahead: your next pick" if ahead else "Whom to pick" if mine
                         else "Their last pick")
                if mine or ahead:
                    suggestions, third, third_why = self._picks(table, seen)
                    if third is None:  # the order of two picks of one turn is meant so
                        suggestions = checker.suggestions(suggestions, lambda hero: any(
                            seen.beaten(hero, one) for one in table.picks[THEIRS]),
                            late_pick(table))
                    suggestions = checker.first_words(suggestions)
                likely = enemies.replies()
            else:
                title = "Whom to ban" if mine else "Whom they may ban"
                if mine:
                    suggestions = self._bans(bans, target.kind)
                likely = bans.likely_final_bans()
            if not suggestions and (mine or ahead):
                nothing = self._nothing(table, seen, target)
        return Advice(
            target, title, ahead,
            tuple(_with_builds(s, table) for s in suggestions), nothing,
            caution or self._caution(table, target, suggestions), _rests(enemies), likely,
            enemies.threats(),
            self._gaps(table),
            weaknesses(table.pool, roles, self.library, seen, seen.popular(SEEN), self._names),
            review(enemies, bans, self._not_taken(table, seen)) if target is None else (),
            self._proposals(table, target), self._notes(table, seen, target),
            self._plan(table, enemies, third, third_why) if target else None,
            # Two heroes meant for one turn are no choice between them.
            _close(suggestions) and not (third and table.draft.turn().left > 1),
            self._entered(situation, table.their_style), table.their_style,
            Fight(enemies, self._reader, self.roles.interplay, self._strength(
                situation.group)).checked(checker)
            if _fought(situation.draft) else None)

    def _strength(self, group: str | None) -> Strength:
        if group not in self._strengths:
            self._strengths[group] = Strength(self._observations(group), self.roles)
        return self._strengths[group]

    def think(self, situation: Situation, advice: Advice,
              cancelled: Callable[[], bool] = lambda: False) -> Advice:
        """The same advice with its suggestions thought through to the end of the draft, for the
        background: `advise` answers at once, and this replaces its list when it is ready. Raises
        `ahead.Cancelled` as soon as nobody waits for it any more. Without counted matches there
        is nothing to think with, and the advice stays as it is."""
        seen, target = self._observations(situation.group), advice.target
        if target is None or target.side is not MINE and not advice.ahead or (
                not advice.suggestions or not seen.pairings):
            return advice
        table = self._table(situation)
        ahead = Ahead(table, seen, self.roles, self._strength(situation.group), cancelled)
        checker = Checker(seen, seen.name)
        if target.kind is Kind.FINAL_BAN:
            found = self._thought_bans(advice.suggestions, ahead, checker)
            return replace(advice, suggestions=found, thought=True, close=len(found) > 1 and (
                found[0].outlook.worth - found[1].outlook.worth < SLIGHT))
        if target.kind is not Kind.PICK:
            return advice
        ranking = self._ranking(table, seen)
        extra = {s.hero: self._kept(s) for s in ranking.found}
        quick, first = ahead.quick(), [s.hero for s in advice.suggestions]
        by_worth = sorted(extra, key=lambda hero: (-quick.get(hero, 0.0) - extra[hero], hero))
        told = ahead.think(list(dict.fromkeys([*first, *by_worth]))[:CANDIDATES], extra)
        found = [replace(ranking.judged(hero), outlook=told.outlooks[hero]) for hero in told.order]
        found += [s for s in ranking.found if s.hero not in told.outlooks]
        third, why = None, ""
        if table.my_turn() and ranking.safe_now:
            place = third_in_turn(table) or 0 if told.pair else 0
            third, others = told.order[place], told.order[:2] if told.pair else ()
            why = ranking.why_third(third, tuple(one for one in others if one != third))
        found = tuple(ahead.tell(ranking.shown(s)) for s in _shown(found))
        if not told.pair:
            found = checker.suggestions(found, ahead.beaten, late_pick(table))
        elif third_in_turn(table) is None and ahead.beaten(found[0].hero) and (
                not ahead.beaten(found[1].hero)):
            found = (found[1], found[0], *found[2:])  # both are meant, in either order
        found = checker.first_words(found)
        plan = replace(advice.plan, third=third, third_why=why) if advice.plan else None
        return replace(
            advice, suggestions=tuple(_with_builds(s, table) for s in found), plan=plan,
            caution=self._caution(table, target, found), thought=True,
            close=told.close or found[0].hero not in told.order[:1 + told.pair])

    @staticmethod
    def _kept(suggestion: Suggestion) -> float:
        """What thinking ahead leaves as it is: it knows neither the library nor what the player
        likes. A balanced team was not found to win more, so asking for one decides little."""
        style = suggestion.points(Basis.STYLE)
        balanced = any(r.basis is Basis.STYLE and r.text.startswith("Standard")
                       for r in suggestion.reasons)
        return suggestion.points(Basis.REVIEWED) + suggestion.points(Basis.WARFARE) + (
            min(BALANCED, style) if balanced else style)

    @staticmethod
    def _thought_bans(found: tuple[Suggestion, ...], ahead: Ahead, checker: Checker
                      ) -> tuple[Suggestion, ...]:
        """The final ban by what is left of both teams, whomever they ban."""
        worth = ahead.bans()
        told = [replace(s, outlook=Outlook(s.hero, round(worth[s.hero] + Coach._kept(s), 2)))
                for s in found if s.hero in worth]
        return checker.suggestions(tuple(sorted(told, key=lambda s: (
            -s.outlook.worth, -s.total, s.hero)))) or found

    def about(self, situation: Situation, hero: str) -> tuple[Suggestion, str]:
        """Why a hero does or does not suit the player's pick or ban, and what keeps it from
        being suggested."""
        table = self._table(situation)
        judged, why_not = self._about(situation, table, hero)
        return _with_builds(judged, table), why_not

    def _about(self, situation: Situation, table: Table, hero: str) -> tuple[Suggestion, str]:
        seen = self._observations(situation.group)
        target = situation.target or next_target(situation.draft)
        if target is not None and target.kind is not Kind.PICK:
            return self._about_ban(table, seen, target.kind, hero)
        ranking = self._ranking(table, seen)
        judged = ranking.shown(ranking.judged(hero))
        entry = situation.roster.get(hero)
        if entry is None:
            return judged, "You do not own it."
        if entry.unavailable:
            return judged, "You marked it unavailable."
        if not is_eligible(entry, include_built=situation.include_built):
            return judged, "You have not marked it ready."
        if not table.free(MINE, hero):
            return judged, "It can no longer be picked."
        return judged, _passed_over(judged, self._picks(table, seen)[0])

    def _about_ban(self, table: Table, seen: Observations, kind: Kind, hero: str
                   ) -> tuple[Suggestion, str]:
        bans = BanJudge(table, self.library, seen, self.roles)
        final = kind is Kind.FINAL_BAN
        judged = bans.final_ban(hero, MINE) if final else bans.pre_ban(hero)
        if not table.draft.legal(kind, MINE, [hero]):
            return judged, "It cannot be banned now."
        return judged, _passed_over(
            judged, self._bans(bans, kind) if judged.supported or final else ())

    # Suggestions

    def _not_taken(self, table: Table, seen: Observations) -> str | None:
        """Who was suggested first for the player's last pick, if somebody else was taken."""
        draft, mine = table.draft, table.picks[MINE]
        if not mine or not missing(mine, self.roles):
            return None  # nothing stayed open that anybody could ask about
        before = replace(draft, undone=(), actions=draft.actions[:draft.actions.index(
            Action(Kind.PICK, MINE, mine[-1]))])
        then = self._table(replace(table.situation, draft=before))
        first = self._picks(then, seen)[0][:1]
        return first[0].hero if first and first[0].hero != mine[-1] else None

    def _ranking(self, table: Table, seen: Observations) -> Ranking:
        return Ranking(table, self.library, seen, self.roles, self._names)

    def _picks(self, table: Table, seen: Observations
               ) -> tuple[tuple[Suggestion, ...], str | None, str]:
        """The best five, and which hero is meant for the protected place, with the reason.

        Without anything reviewed or counted there is nothing to rank by, and so nobody.
        """
        if not self.library.size and not seen.pairings:
            return (), None, ""
        ranking = self._ranking(table, seen)
        found, third, why = ranking.with_third() if table.my_turn() else (ranking.found, None, "")
        return tuple(map(ranking.shown, _shown(found))), third, why

    def _bans(self, bans: BanJudge, kind: Kind) -> tuple[Suggestion, ...]:
        """A final ban has to be made, so there all who may be banned are compared, as long as
        anything at all could be known about them."""
        final = kind is Kind.FINAL_BAN
        judged = bans.final_bans(MINE) if final else bans.pre_bans(sorted(self._known))
        known = final and (self.library.size or bans.seen.usable)
        return _shown(sorted((s for s in judged if known or s.supported), key=lambda s: (
            tuple(-part for part in s.order), -bans.seen.popularity(s.hero),
            self._names.get(s.hero, ""), s.hero)))

    @staticmethod
    def _caution(table: Table, target: Target | None, suggestions: tuple[Suggestion, ...]
                 ) -> Note | None:
        if target is None or target.place is not None:
            return None
        if target.kind is Kind.PICK and target.side is MINE and not table.my_turn() and (
                table.places[MINE]):
            return Note("It is not your turn. These are for your next pick, if still free.")
        if target.kind is not Kind.FINAL_BAN or not suggestions:
            return None
        first = suggestions[0]
        if not first.supported:
            return Note("Nothing on record speaks clearly for one of these bans, so the first is "
                        "only a little better than a guess.")
        if _close(suggestions):
            return Note("A close call: the next one is nearly as good.")
        return None

    def _nothing(self, table: Table, seen: Observations, target: Target) -> Note:
        """Why there is no suggestion, starting with what the player can change."""
        if not self._known:
            return Note("No hero data is installed yet, so nobody can be suggested.", Go.DATA)
        if not table.pool and target.kind is not Kind.FINAL_BAN:
            return Note("None of your heroes is marked Ready, so nobody can be suggested. Set your "
                        "heroes under Heroes.", Go.ROSTER)
        if target.kind is not Kind.PICK and (closed := self._closed(table, target)):
            return Note(closed)
        if target.kind is Kind.PICK and not any(table.free(MINE, hero) for hero in table.pool):
            return Note("None of your ready heroes is still free.", Go.ROSTER)
        if not self.library.size and not seen.pairings and self._top_players_wait(seen):
            return Note("No counter or synergy is reviewed yet, so there is no evidence for a "
                        "suggestion. The top players' counted matches are on this PC but not used, "
                        "because they are not your league. You can switch them on under Basis.",
                        Go.TOP_PLAYERS)
        if not self.library.size and not seen.pairings:
            return Note("No counter or synergy is reviewed yet, and no counted pairings are in "
                        "use. Without evidence nothing is suggested, and nothing is made up. "
                        "Review entries in the Library to get suggestions.", Go.REVIEW)
        return Note("Nothing that was reviewed or clearly observed speaks for a hero here. No "
                    "suggestion is better than a guess.",
                    None if self.library.size else Go.REVIEW)

    def _closed(self, table: Table, target: Target) -> str:
        """Why no ban at all can be made here now, for example a place clicked too early."""
        heroes = (table.picks[THEIRS] if target.kind is Kind.FINAL_BAN else sorted(self._known))
        if table.draft.legal(target.kind, MINE, heroes):
            return ""
        problems = table.draft.check(Action(target.kind, MINE, heroes[0] if heroes else "any"))
        return problems[0].message if problems else ""

    def _top_players_wait(self, seen: Observations) -> bool:
        """Whether usable statistics of the top players are here and not in use."""
        return seen.group != TOP and self._observations(TOP).pairings

    # What goes with them

    def _entered(self, situation: Situation, looks: StyleGuess | None) -> dict[str, str]:
        """For each hero in the draft why it was taken or banned, as far as anything says so. The
        last thing that happened to it counts."""
        found: dict[str, str] = {}
        roster = frozenset(situation.roster.items())
        for place, action in enumerate(situation.draft.actions):
            before = replace(situation, target=None, draft=replace(
                situation.draft, actions=situation.draft.actions[:place], undone=()))
            # Their pre-bans are explained by how their team looks by now, all else by what was
            # known at that step. So nearly everything stays as it was with the next hero.
            now = looks if action.kind is Kind.PRE_BAN and action.side is THEIRS else None
            key = (before.draft.rules.version, before.draft.first, before.draft.league,
                   before.draft.actions, action, roster, situation.include_built,
                   situation.playstyles, situation.group, before.draft.warfare_rule, now)
            if key not in self._told:
                if len(self._told) >= REMEMBERED:
                    self._told.clear()
                self._told[key] = self._why(before, action, now)
            if action.kind is Kind.PRE_BAN and found.get(action.hero) and action.side is THEIRS:
                continue  # both sides banned it: the player's own reason stays
            # Who is banned at the end gets the reason for the ban, not the one for the pick.
            found[action.hero] = self._told[key]
        return {hero: why for hero, why in found.items() if why}

    def _why(self, before: Situation, action: Action, looks: StyleGuess | None) -> str:
        seen, roles, hero = self._observations(before.group), self.roles, action.hero
        if hero not in self._known:
            return ""
        table, mine = self._table(before), action.side is MINE
        if action.kind is Kind.PICK:
            if not mine:
                return entered.their_pick(table, self.library, seen, roles, hero)
            if not self.library.size and not seen.pairings:
                return ""
            ranking = self._ranking(table, seen)
            return entered.said(ranking.shown(ranking.judged(hero)))
        bans = BanJudge(table, self.library, seen, roles)
        if action.kind is Kind.PRE_BAN:
            return entered.own_pre_ban(bans, hero) if mine else entered.their_pre_ban(
                seen, self._style_reader(before.group), looks, hero)
        return (entered.own_final_ban if mine else entered.their_final_ban)(bans, hero)

    def _plan(self, table: Table, enemies: Enemies, third: str | None, why: str) -> Plan:
        """What the whole team is heading for. Without places left nothing is open any more."""
        mine, left = table.picks[MINE], table.places[MINE] > 0
        held, roles = Cover(table, self.library, enemies.seen).held, enemies.roles
        styles = table.situation.playstyles
        return Plan(
            tuple(need.plain for need in missing(mine, roles)) if mine and left else (),
            third, why,
            tuple(enemy for enemy in table.draft.protected(THEIRS)
                  if left and not held[enemy].answers),
            tuple(STYLE_NAMES[style] for style in Playstyle if style in styles))

    def _gaps(self, table: Table) -> tuple[Gap, ...]:
        mine, roles = table.draft.lineup(MINE), self.roles
        if len(mine) < 2 or not table.places[MINE]:
            return ()
        free = [hero for hero in sorted(table.pool, key=lambda h: self._names[h])
                if table.free(MINE, hero)]
        return tuple(Gap(need.name, need.roles, tuple(
            hero for hero in free if roles.set(hero) & set(need.roles)))
            for need in missing(mine, roles))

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
                 "Library: nothing is reviewed yet. Proposals wait in Settings, "
                 "Advanced, Check entries.",
                 None if size else Go.REVIEW),
            _statistics_note(seen)]
        if self._second_is_protected(table, target):
            notes.append(Note("Of the two picks you make now, the second is your third pick. It "
                              "gets Ban Protection."))
        unlisted = [hero for hero in table.picks[MINE] + table.picks[THEIRS]
                    if hero not in self._known]
        if unlisted:
            notes.append(Note(f"Known by name only: {', '.join(map(seen.name, unlisted))}. The "
                              "advice cannot take them into account."))
        if not table.situation.playstyles:
            notes.append(Note("No playstyle is chosen, so none is considered."))
        rule, left_out = table.warfare, "Not considered: "
        if rule is None or not rule.understood:
            left_out += "Warfare Rules, "
        if rule:
            notes.append(Note(f"Warfare Rule {rule.rule.name}: {rule.about}"))
            notes += [
                Note(f"It {'helps' if change.helps else 'works against'} {STYLE_NAMES[style]}: "
                     f"{change.text}.")
                for style, change in rule.styles().items() if style in table.situation.playstyles]
        return (*notes, Note(left_out + NOT_CONSIDERED))

    @staticmethod
    def _second_is_protected(table: Table, target: Target | None) -> bool:
        turn, place = table.draft.turn(), len(table.picks[MINE]) + 1
        protected = table.draft.rules["protected_picks"].value or []
        return (turn is not None and target == next_target(table.draft)
                and turn.kind is Kind.PICK and turn.side is MINE and turn.left == 2
                and place not in protected and place + 1 in protected)


def _fought(draft: Draft) -> bool:
    """Whether both final bans are made, so that everybody who fights is known."""
    return draft.finished and all(draft.chosen(Kind.FINAL_BAN, side) for side in Side)


def _with_builds(suggestion: Suggestion, table: Table) -> Suggestion:
    usual, entry = table.builds.usual(suggestion.hero), None
    if suggestion.hero not in table.picks[THEIRS]:  # their hero is not mine, though I own it
        entry = table.situation.roster.get(suggestion.hero)
    own = table.builds.beside_others(suggestion.hero, entry.speed if entry else None)
    said = " ".join(filter(None, (usual.text, own, usual.origin)))
    return replace(suggestion, built=said) if usual.text else suggestion


def _close(suggestions: tuple[Suggestion, ...]) -> bool:
    """Whether the first is hardly better than the second."""
    if not suggestions[1:]:
        return False
    first, second = suggestions[:2]
    return first.total - second.total < THIN and first.general == second.general


def _rests(enemies: Enemies) -> Note | None:
    found = enemies.rests_on()
    if found is None:
        return None
    hero, needing, every = found
    return Note(f"Your line-up rests on {enemies.name(hero)}: {needing} of its {every} answers and "
                "combinations on record need this hero, whom the opponent may ban at the end.")


def _statistics_note(seen: Observations) -> Note:
    if seen.group is None:
        return Note("Statistics: no league is chosen to compare with, so none are used. "
                    "Choose it under Meta, Statistics.", Go.STATISTICS)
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


def _passed_over(judged: Suggestion, best: tuple[Suggestion, ...]) -> str:
    """What to say about a hero who was judged: nothing if it is among those suggested."""
    if any(suggestion.hero == judged.hero for suggestion in best):
        return ""
    if judged.supported and best:
        return (f"Others come first: it adds up to {judged.total}, the last one suggested to "
                f"{best[-1].total}.")
    if any(reason.points > 0 and reason.basis in EVIDENCE for reason in judged.reasons):
        return "What speaks against it weighs at least as much as what speaks for it."
    return "Nothing on record speaks for it here."


def _shown(ranked: list[Suggestion]) -> tuple[Suggestion, ...]:
    """The first ones, each with who could stand in for it."""
    return tuple(replace(s, alternatives=_others_like(s, ranked)) for s in ranked[:SUGGESTIONS])


def _others_like(chosen: Suggestion, ranked: list[Suggestion]) -> tuple[str, ...]:
    """Two others for the same purpose, or else the next best."""
    def about(suggestion: Suggestion) -> set[str]:
        return {hero for reason in suggestion.reasons if reason.points > 0
                for hero in reason.heroes}

    purpose = about(chosen)
    others = [s for s in ranked if s.hero != chosen.hero]
    same = [s.hero for s in others if about(s) & purpose]
    return tuple(dict.fromkeys((*same, *(s.hero for s in others))))[:2]
