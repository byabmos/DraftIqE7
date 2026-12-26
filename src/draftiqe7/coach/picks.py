"""Judging one hero as the player's next pick."""

import math
from dataclasses import replace
from functools import cached_property

from draftiqe7.coach.battle import WEAK_ELEMENT, certainly_faster, weak_element
from draftiqe7.coach.builds import Faster
from draftiqe7.coach.chain import first_helped, sequence
from draftiqe7.coach.cover import OPEN_THREAT, Cover
from draftiqe7.coach.evidence import (
    FIELD,
    MIN_BATTLES,
    STRONG,
    TOO_OFTEN,
    UNDER_HALF,
    WEIGHT,
    Library,
    Observations,
    beyond_chance,
    fitted,
    hits_own_side,
    listed,
    once,
    reviewed,
    split,
    tempered,
    warned,
    weight,
)
from draftiqe7.coach.interplay import Link, weighed
from draftiqe7.coach.model import EVIDENCE, Basis, Reason, Suggestion
from draftiqe7.coach.passives import has
from draftiqe7.coach.plan import OPEN
from draftiqe7.coach.roles import Role, opening_move
from draftiqe7.coach.shape import WANTED, Roles, fitting, fitting_plainly, missing, said_plainly
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.entries import Confidence, Kind
from draftiqe7.roster import Playstyle
from draftiqe7.skills.model import What, Who

MINE, THEIRS = Side.MINE, Side.THEIRS
# What the first and the second chosen style add that a hero fits. More than one step of an
# observed result, so that a style is felt, and less than a clear answer to an enemy.
STYLE = (3, 1)
# How rarely a hero is the very first pick, as a share of its own picks, and what that costs
# for the first pick of the draft. A hero taken without regard to order would be at 10%.
SELDOM_OPENED = ((0.02, -4), (0.05, -2))
# What the worst answer that is still open costs, by how surely it comes; twice that before the
# opponent has anybody.
COMES = ((0.6, -3), (0.25, -2), (0.0, -1))
# How often a hero is banned at the end after being picked, and what it is then worth to have
# it in the protected place. In any other place it costs the same. One in five is banned.
OFTEN_BANNED = ((0.35, 2), (0.25, 1))
NOTHING = Reason(Basis.FACT, "Nothing on record speaks for it in this draft. It is ready and free.",
                 brief="Ready and free")
# The heroes they may still pick who would fit how their team looks: from how many of them on, and
# from what lead on it counts, and what. Little, since both are a guess.
THEIR_STYLE = (4, 0.25, 1)
# What it costs an opener that one of theirs is usually faster, and what it is then worth to
# need no first turn. As little as one step of an observed result, since nobody knows the gear
# of this opponent.
OUTRUN = (-2, 1)
NEVER_MET = -5  # what it costs that nothing at all is counted of a hero
HAVE_TO_HIT = {Role.DAMAGE, Role.BRUISER, Role.DEBUFFER, Role.CONTROL}
COMMON = 0.1  # picked in so many matches, a partner is one to plan with
EVEN = 0.5  # won so often, a hero at least holds against another one
LATE = 4  # from this pick of mine on most of their team is known
PLACES = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}


def third_in_turn(table: Table) -> int | None:
    """Where in the turn the protected pick comes, if this turn has several picks: 0 or 1."""
    turn = table.draft.turn()
    if turn is None or turn.side is not MINE or turn.left < 2:
        return None
    place = len(table.picks[MINE]) + 1
    protected = table.draft.rules["protected_picks"].value or []
    return next((n for n in range(turn.left) if place + n in protected), None)


def late_pick(table: Table) -> bool:
    """Whether my fourth or fifth pick is due: most of their team is known by then."""
    turn = table.draft.turn()
    together = turn.left if turn is not None and turn.side is MINE else 1
    return len(table.picks[MINE]) + together >= LATE


class PickJudge:
    def __init__(self, table: Table, library: Library, seen: Observations, roles: Roles) -> None:
        self.table, self.library, self.seen, self.roles = table, library, seen, roles
        self.name = seen.name
        self.mine, self.theirs = table.picks[MINE], table.picks[THEIRS]
        self.lacking = missing(self.mine, roles)
        self.gaps = self.lacking if len(self.mine) >= 2 else ()
        self.fixed = [enemy for enemy in table.draft.protected(THEIRS)
                      if table.places[MINE]]  # no ban takes them any more
        self.place = len(self.mine) + 1
        self.protected = self.place in (table.draft.rules["protected_picks"].value or [])
        self.safe_now = self.protected or third_in_turn(table) is not None
        self.styles = table.situation.playstyles
        self.cover = Cover(table, library, seen)

    def judge(self, hero: str) -> Suggestion:
        self._shares = self._adds(hero)
        reasons, risks = self._reviewed(hero)
        joined = any(r.points > 0 and r.heroes and set(r.heroes) <= set(self.mine)
                     for r in reasons)
        better, worse = self._observed(hero)
        reasons = once(reasons + better, self.seen)
        risks = once(risks + worse, self.seen)
        if (record := self.seen.record(hero)) and record.points:
            (reasons if record.points > 0 else risks).append(record)
        if unknown := self._never_met(hero):
            risks.append(unknown)
        loses = sum(r.points for r in (*reasons, *risks) if r.basis in EVIDENCE) < 0
        risks += self._exposed(hero)
        for habit in (self._seldom_opened(hero), self._often_banned(hero)):
            if habit:
                (reasons if habit.points > 0 else risks).append(habit)
        if not self.mine and not self.theirs:
            reasons += self._partners_ready(hero)
        if self.table.places[THEIRS] and (field := self._open_field(hero)):
            (reasons if field.points >= 0 else risks).append(field)
        if self.table.places[THEIRS] and (coming := self._for_their_style(hero)):
            (reasons if coming.points > 0 else risks).append(coming)
        if weak := self._weak_element(hero):
            risks.append(weak)
        if under := self.table.under_the_rule(hero):
            (reasons if under.points > 0 else risks).append(under)
        good, bad = self._skills(hero)
        reasons += good
        risks += bad
        if start := self._first_turn(hero):
            (reasons if start.points > 0 else risks).append(start)
        reasons += self._order(joined)
        reasons += self._shape(hero, loses)
        reasons += self._speed(hero)
        reasons = self._for_the_team(hero, reasons) or [NOTHING]
        risks = sorted(risks, key=lambda r: r.points)
        reasons.sort(key=lambda r: (not r.leads, -r.points, list(Basis).index(r.basis)))
        return Suggestion(
            hero, tuple(reasons), tuple(risks), self._unknown(hero, reasons, risks),
            not_reviewed=tuple(item.entry.claim for item in self.library.waiting.get(hero, ())
                               if set(item.entry.named) & {*self.mine, *self.theirs}))

    # The team as a whole

    def _adds(self, hero: str) -> dict[str, float]:
        """What part of its answer to each enemy my team does not have yet."""
        shares = {enemy: self.cover.share(hero, enemy) for enemy in self.theirs}
        answered = [enemy for enemy in self.theirs if self.cover.answer(hero, enemy) > 1]
        if len(answered) == 1 and len(self.cover.beaten_by(hero)) > 1:
            shares[answered[0]] = 0.0  # one answer does not make up for two who beat it
        return shares

    def _for_the_team(self, hero: str, reasons: list[Reason]) -> list[Reason]:
        """The first line says what the hero does for the team, before the single matchups."""
        held = [self.cover.held[enemy] for enemy in self.theirs
                if self._shares[enemy] and self.cover.answer(hero, enemy) > 1]
        new = sorted((h for h in held if not h.answers),
                     key=lambda h: (h.enemy not in self.fixed, -len(h.beats)))
        spare = [h for h in held if len(h.answers) == 1]
        if new:
            first, others = new[0], [self.name(h.enemy) for h in new[1:]]
            who = self.name(first.enemy)
            text = f"Nobody of yours answers {who} yet" + (
                f", who beats {listed(map(self.name, first.beats))}" if first.beats else "")
            text += (", and it has Ban Protection" if first.enemy in self.fixed else "")
            text += f". {self.name(hero)} does" + (
                f", and {listed(others)} too." if others else ".")
            return [*reasons, self._leading(
                first.enemy, text, f"First answer to {listed([who, *others])}", reasons,
                OPEN_THREAT if first.open_threat or first.enemy in self.fixed else 0)]
        whole = [r for r in reasons if r.basis is Basis.REVIEWED and r.points > 1
                 and r.heroes and set(r.heroes) <= set(self.mine)]
        filled = [r for r in reasons if r.basis is Basis.FACT and r.points > 0]
        if lead := (whole or filled)[:1]:
            return [replace(r, leads=r is lead[0]) for r in reasons]
        if spare:
            only = self.name(spare[0].answers[0][1])
            who = listed(self.name(h.enemy) for h in spare)
            return [*reasons, self._leading(
                spare[0].enemy, f"A second answer to {who}, should {only} be banned.",
                f"Second answer to {who}", reasons, 0)]
        return reasons

    @staticmethod
    def _leading(enemy: str, text: str, short: str, reasons: list[Reason], points: int
                 ) -> Reason:
        """Counted with the kind of evidence it rests on."""
        rests = max((r for r in reasons if enemy in r.heroes and r.basis in EVIDENCE),
                    key=lambda r: r.points)
        return Reason(rests.basis, text, points, (enemy,), confidence=rests.confidence,
                      sample=rests.sample, day=rests.day, source=rests.source, brief=short,
                      leads=True)

    def completed(self, judged: Suggestion) -> Suggestion:
        """The same with a weakness named, or the plain word that none is on record.

        Only for the few that are shown: it looks through everything counted about a hero.
        """
        if (record := self.seen.record(judged.hero)) and not record.points:
            judged = replace(judged, reasons=(*judged.reasons, record))
        if judged.risks:
            return judged
        limits = [Reason(Basis.REVIEWED, f"{r.subject}: {limit}") for r in judged.reasons
                  if r.points > 0 and r.subject for limit in r.watch[:1]]
        lost = [pair for pair in self.seen.matchups(judged.hero)
                if pair.gap < 0 and self.seen.clear(pair)
                and self.table.free(THEIRS, pair.other)]
        if lost:
            worst = min(lost, key=lambda pair: (beyond_chance(pair), pair.other))
            limits.append(replace(self.seen.reason(
                worst, f"The opponent can still pick {self.name(worst.other)}. Against that "
                "hero it"), points=0, effect=0.0,
                brief=f"{self.name(worst.other)} still open: {worst.win.value:.0%} won"))
        return replace(judged, risks=tuple(limits) or (Reason(
            Basis.FACT, "No weakness is on record. That does not mean there is none.",
            brief="None is on record"),))

    def headline(self, judged: Suggestion, in_time: bool) -> str:
        """The one reason to show in a match, in plain words and without figures.

        `in_time`: it meets a need that other picks would leave open.
        """
        hero, name = judged.hero, self.name
        enemies = sorted((enemy for enemy in self.theirs if self.cover.answer(hero, enemy) > 1),
                         key=lambda enemy: enemy not in self.fixed)
        # Whoever wins every second match is not strong against anybody.
        strong = [enemy for enemy in enemies if self.seen.strong(hero, enemy) is not False]
        does, said = ("Strong", strong) if strong else ("Holds", enemies)
        found = [(r.points + OPEN * (in_time and r.basis is Basis.FACT), r.plain)
                 for r in judged.reasons if r.plain and r.points > 0]
        # What a skill does to somebody says more than that it was won: where the matches agree,
        # it is the reason for them, and so it is said in their place.
        found += [(sum(o.points for o in judged.reasons if o.basis is Basis.OBSERVED
                       and set(o.heroes) == set(r.heroes)) + 0.5, r.plain)
                  for r in judged.reasons if r.basis is Basis.SKILLS and r.plain and not r.points]
        found.append((sum(r.points for r in judged.reasons if set(r.heroes) & set(enemies)),
                      fitted(*(f"{does} against {listed(map(name, said[:most]))}"
                               for most in (3, 2, 1))) if enemies else self._something(hero)))
        best = max(found, key=lambda entry: entry[0])[1]
        short = self.roles.short(hero, name)
        if beaten := self.cover.beaten_by(hero) or [
                enemy for enemy in self.theirs if self.seen.beaten(hero, enemy)]:
            return warned(best, f"weak to {name(beaten[0])}", **short)
        # The hardest answer that is still open, where it wins clearly and not just seldom comes.
        for risk in judged.risks:
            if risk.brief.endswith("can still answer") and risk.points <= -2 and (
                    len(risk.heroes) == 1 and self.seen.strong(risk.heroes[0], hero)):
                return warned(best, risk.brief, f"{name(risk.heroes[0])} is open", **short)
        # A hero of the style whose results speak against it stays behind, and says so.
        behind = any(r.basis is Basis.STYLE and not r.points and r.plain for r in judged.reasons)
        if behind and sum(judged.points(basis) for basis in EVIDENCE) < 0:
            record = self.seen.record(hero)
            return "Fits your playstyle, but " + (self._loses(hero) if (
                record and record.effect < 0) else "not against this team")
        return best

    def _loses(self, hero: str) -> str:
        """That it wins less than the average hero, in words that fit the figure."""
        won = self.seen.hero(hero).win.value
        return TOO_OFTEN if won <= 1 - STRONG else UNDER_HALF if won < EVEN else "under average"

    def _something(self, hero: str) -> str:
        """For a hero for whom nothing clear speaks: the best that was counted all the same, or
        what it can do in a team. A card without a word helps nobody."""
        seen, found = self.seen, []
        for enemy in self.theirs:
            if (pair := seen.matchup(hero, enemy, clear=False)) and pair.win.value >= EVEN:
                found.append((pair.gap, f"Holds against {self.name(enemy)}"))
        for ally in self.mine:
            if (pair := seen.pair(hero, ally, clear=False)) and pair.win.value >= EVEN:
                found.append((pair.gap, f"Holds its own beside {self.name(ally)}"))
        if (good := max(found, default=None)) and good[0] > 0:
            return fitted(good[1], "Holds against one of theirs")
        roles = self.roles.of(hero)
        if roles:
            return f"Can be your {roles[0].role}"
        facts = self.roles.hero(hero)
        return "Strengthens your whole team" if facts and has(
            facts, What.BUFF, who=(Who.ALLIES,)) else "Ready and still free"

    # Reviewed knowledge

    def _reviewed(self, hero: str) -> tuple[list[Reason], list[Reason]]:
        table, name = self.table, self.name
        left = table.places[MINE] - 1  # picks after this one
        reasons, opens = [], []
        done: set[str] = set()  # each enemy and each partner counts once, by the best entry
        # What is complete comes first: an entry still missing somebody must not use up a partner.
        for item in sorted(self.library.does.get(hero, ()), key=lambda item: not set(
                item.entry.heroes) <= {hero, *self.mine}):
            entry = item.entry
            others = [other for other in entry.heroes if other != hero]
            absent = [other for other in others if other not in self.mine]
            if absent and not table.can_complete(MINE, absent, left):
                continue
            together = f" together with {listed(map(name, others))}" if others else ""
            later = f" You still need {listed(map(name, absent))}." if absent else ""
            full = 1 if absent else weight(item)
            if entry.kind is Kind.COUNTER:
                hit = [enemy for enemy in entry.against if enemy in self.theirs]
                if hit:
                    new = [enemy for enemy in hit if enemy not in done]
                    done.update(new)
                    worth = {enemy: tempered(item, self.seen, enemy) for enemy in new}
                    reasons.append(reviewed(
                        item, f"Answers {listed(map(name, hit))}{together}.{later}"
                        + "".join(said for _, said in worth.values()),
                        sum(math.ceil(min(full, points) * self._shares[enemy])
                            for enemy, (points, _) in worth.items()), (*hit, *others),
                        "" if absent else f"Against {listed(map(name, hit))}"))
            elif len(absent) == len(others):
                opens.append((item, others))
            else:
                here = [other for other in others if other in self.mine]
                new = [other for other in here if other not in done]
                done.update(new)
                what = ("Works" if entry.kind is Kind.SYNERGY
                        else "Part of a team" if absent else "Completes a team")
                reasons.append(reviewed(
                    item, f"{what} with {listed(map(name, others))}.{later}",
                    full if new else 0, others,
                    "" if absent else f"With {listed(map(name, others))}",
                    plain=f"Works well with {name(here[0])}"))
        if opens:
            item, _ = opens[0]
            partners = list(dict.fromkeys(other for _, others in opens for other in others))
            reasons.append(reviewed(
                item, f"Can still be combined with {listed(map(name, partners[:3]))}, whom you "
                "have ready.", 0 if self.mine or self.theirs else 1, partners[:3],
                plain=f"Works well with your {name(partners[0])}"))
        return reasons, self._own_side(hero) + self._countered(hero)

    def _own_side(self, hero: str) -> list[Reason]:
        """Counters between this hero and the player's own picks, whichever way they work.

        Many effects reach only the enemy, so by itself it is a warning. It counts against the
        hero if the entry says that both sides are hit, or if the pair clearly did worse.
        """
        found, name = [], self.name
        team = {hero, *self.mine}
        for doer, items in ((d, self.library.does.get(d, ())) for d in (hero, *self.mine)):
            for item in items:
                entry = item.entry
                hit = [ally for ally in entry.against
                       if ally in team and (doer == hero) != (ally == hero)]
                if entry.kind is not Kind.COUNTER or not hit or not team.issuperset(entry.heroes):
                    continue
                other = hit[0] if doer == hero else doer
                pair = self.seen.pair(hero, other)
                bad = hits_own_side(item) or pair is not None and pair.gap < 0
                text = (f"May also hit your {listed(map(name, hit))}." if doer == hero
                        else f"Your {name(doer)} may also hit it.")
                found.append(reviewed(item, f"{text} {entry.claim}",
                                      -weight(item) if bad else 0, (other,), brief=text))
        return found

    def _countered(self, hero: str) -> list[Reason]:
        """What reviewed entries say against it, by the opponent's heroes who are there."""
        name, found, done = self.name, [], set()
        for item in self.library.against.get(hero, ()):
            heroes = item.entry.heroes
            absent = [enemy for enemy in heroes if enemy not in self.theirs]
            if not absent:
                new = not done & set(heroes)
                done.update(heroes)
                found.append(reviewed(
                    item, f"{listed(map(name, heroes))} of the opponent "
                    f"{'counters' if len(heroes) == 1 else 'counter'} it.",
                    -tempered(item, self.seen, hero)[0] if new else 0, heroes))
        return found

    def _exposed(self, hero: str) -> list[Reason]:
        """Counters the opponent can still pick. Only the hardest one costs something, and
        little: otherwise the heroes the library knows best would always come last. Without a
        pick left there is none."""
        table, name, found = self.table, self.name, []
        for item in self.library.against.get(hero, ()):
            heroes = item.entry.heroes
            absent = [enemy for enemy in heroes if enemy not in self.theirs]
            if absent and table.can_complete(THEIRS, absent, table.places[THEIRS]):
                worth = tempered(item, self.seen, hero)[0]
                cost = (2 if worth >= WEIGHT[Confidence.HIGH]
                        else 1 if worth >= WEIGHT[Confidence.MEDIUM] else 0)
                found.append(reviewed(
                    item, f"The opponent can still answer with {listed(map(name, heroes))}.",
                    -cost, heroes, brief=f"{listed(map(name, heroes))} can still answer"))
        # The first pick is the most exposed of all: the opponent has all five answers left.
        lost = self.seen.feared(hero) if self.theirs else self.seen.beaten_by(hero)
        feared = [pair for pair in lost if table.free(THEIRS, pair.other)]
        if feared:
            # Whoever nearly always comes when nobody bans it weighs more than a rare answer.
            worst = min(feared, key=lambda pair: (
                beyond_chance(pair) * self.seen.opened(pair.other), pair.other))
            comes = self.seen.opened(worst.other)
            found.append(replace(self.seen.reason(
                worst, f"The opponent can still pick {name(worst.other)}, who is taken in "
                f"{comes:.0%} of the matches where nobody pre-bans it. Against that hero it"),
                effect=0.0, points=next(cost for least, cost in COMES if comes >= least)
                * (1 if self.theirs else 2),
                brief=f"{name(worst.other)} can still answer"))
        found.sort(key=lambda reason: reason.points)
        return [found[0], *(replace(r, points=0) for r in found[1:2])] if found else []

    def _never_met(self, hero: str) -> Reason | None:
        """Where thousands of others are counted and this one is not, hardly anybody brings it.
        How good it is stays unknown, and so it comes behind those of whom it is known."""
        if not self.seen.pairings or self.seen.record(hero):
            return None
        return Reason(
            Basis.MET, f"Hardly anybody among {self.seen.players.lower()} brings it, so how well "
            "it does is not known.", NEVER_MET, source=self.seen.players,
            day=self.seen.origin.until, brief="Hardly anybody brings it")

    def _seldom_opened(self, hero: str) -> Reason | None:
        """A hero taken late as an answer looks good in every figure, but not as an opening."""
        early = len(self.mine) + len(self.theirs)
        stats = self.seen.hero(hero) if early < 3 else None
        if stats is None or stats.first is None or not stats.pick.sample or (
                stats.pick.value * stats.pick.sample < MIN_BATTLES):
            return None
        opened = stats.first.value / stats.pick.value
        cost = next((points for most, points in SELDOM_OPENED if opened < most), 0)
        if not cost:
            return None
        return Reason(
            Basis.MET, f"Usually taken late, as an answer: {opened:.1%} of its picks among "
            f"{self.seen.players.lower()} were the very first pick.",
            cost if not early else int(cost / 3), sample=stats.pick.sample, day=stats.pick.date,
            source=self.seen.players, brief="Usually taken late")

    def _often_banned(self, hero: str) -> Reason | None:
        """A hero the opponent bans at the end does not fight, unless it is the third pick.
        This is a habit of other players and no strength."""
        stats = self.seen.hero(hero)
        if stats is None or stats.ban is None or not stats.ban.sample:
            return None
        points = next((points for least, points in OFTEN_BANNED if stats.ban.value >= least), 0)
        if not points:
            return None
        if self.table.places[MINE] == 1:
            points = 0  # no later pick could make up for it, whoever it is
        text = (f"Banned at the end after {stats.ban.value:.0%} of {stats.ban.sample:,} picks "
                f"among {self.seen.players.lower()}")
        return Reason(
            Basis.MET, f"{text}. Your third pick has Ban Protection." if self.safe_now else
            f"{text}. Only your third pick has Ban Protection.",
            points if self.safe_now else -points, sample=stats.ban.sample, day=stats.ban.date,
            source=self.seen.players, brief="Often banned at the end")

    # Counted matches

    def _observed(self, hero: str) -> tuple[list[Reason], list[Reason]]:
        """Clearly better and clearly worse results than expected."""
        seen = self.seen
        found = [(seen.matchup(hero, enemy), f"Against {self.name(enemy)} it")
                 for enemy in self.theirs]
        found += [(seen.pair(hero, ally), f"With {self.name(ally)} the team")
                  for ally in self.mine]
        found = [replace(seen.reason(pair, text), plain="" if pair.other in self.theirs else
                         f"Works well with {self.name(pair.other)}")
                 for pair, text in found if pair]
        known = {other for reason in found if reason.effect for other in reason.heroes}
        for enemy in self.theirs:  # lost, though no worse than its own results let expect
            if enemy not in known and (lost := seen.loses(hero, enemy)):
                found = [reason for reason in found if reason.heroes != (enemy,)]
                against = f"Against {self.name(enemy)} it"
                found.append(replace(
                    seen.reason(lost, f"{against} still lost more often: it"),
                    points=-1, effect=-0.5, brief=seen.reason(lost, against).brief))
        found = [self._scaled(reason) for reason in found]
        better, worse = split(found)
        named = seen.named(hero, self.mine)
        return better + ([named] if named else []), worse

    def _scaled(self, reason: Reason) -> Reason:
        """An observed answer counts by what it adds to the team, and a partner by how probably
        it is still there after the bans: with Ban Protection for sure."""
        other = reason.heroes[0]
        if other in self.mine:
            share = 1.0 if other in self.table.draft.protected(MINE) else 1 - self._lost(other)
        else:
            share = self._shares.get(other, 1.0) if reason.effect > 0 else 1.0
        points = math.ceil(abs(reason.points) * share)
        return reason if share == 1 else replace(
            reason, points=points if reason.points > 0 else -points, effect=reason.effect * share)

    def _lost(self, hero: str) -> float:
        """How often the opponent bans this hero at the end."""
        stats = self.seen.hero(hero)
        return stats.ban.value if stats and stats.ban and stats.ban.sample else 0.0

    def _partners_ready(self, hero: str) -> list[Reason]:
        """For the very first pick, when there is nobody yet to fit or to answer."""
        pairs = [pair for pair in self.seen.partners(hero)
                 if pair.other in self.table.pool and self.table.free(MINE, pair.other)]
        if not pairs:
            return []
        # Of two about as good, the one who can be counted on: a rare hero is seldom taken after.
        often = {pair.other: self.seen.popularity(pair.other) for pair in pairs}
        best = max(pairs, key=lambda pair: (
            beyond_chance(pair) * min(1.0, often[pair.other] / COMMON), pair.other))
        more = f" {len(pairs) - 1} more of your ready heroes did well with it." if pairs[1:] else ""
        reason = self.seen.reason(
            best, f"With {self.name(best.other)}, whom you have ready, the team")
        return [replace(reason, text=reason.text + more, points=min(2, reason.points),
                        plain=f"Works well with your {self.name(best.other)}" if (
                            often[best.other] >= COMMON / 2) else "")]

    def _open_field(self, hero: str) -> Reason | None:
        """How it does against those one is likely to meet. It counts by the picks the opponent
        still has: in full before the first one, nothing after the last."""
        seen = self.seen
        met = [(pair, effect) for pair, effect in seen.field(hero)
               if self.table.free(THEIRS, pair.other)]
        pairs, effects = [pair for pair, _ in met], [effect for _, effect in met]
        if len(pairs) < FIELD // 2:
            return None
        better, worse = sum(e >= 1 for e in effects), sum(e <= -1 for e in effects)
        share = (better - worse) / len(pairs)
        size = 4 if abs(share) >= 0.3 else 2 if abs(share) >= 0.1 else 0
        size = size * self.table.places[THEIRS] // self.table.draft.rules.team_size
        return Reason(
            Basis.OBSERVED, f"The opponent can still pick anybody. Of the {len(pairs)} most met "
            f"heroes it was counted against, it did clearly better against {better} and clearly "
            f"worse against {worse}.", size if share > 0 else -size,
            sample=min(pair.win.sample for pair in pairs), day=pairs[0].win.date,
            source=seen.players, effect=sum(effects) / len(pairs),
            brief=f"Better against {better} of the {len(pairs)} most met",
            plain="Good against many heroes you may meet")

    def _for_their_style(self, hero: str) -> Reason | None:
        """How it does against those of the most met who would fit how their team looks."""
        looks, (least, lead, points) = self.table.their_style, THEIR_STYLE
        if looks is None or looks.confidence is Confidence.LOW:
            return None
        wanted = {role for style in looks.styles for role in WANTED.get(style, ())}
        met = [(pair, effect) for pair, effect in self.seen.field(hero)
               if self.roles.set(pair.other) & wanted and self.table.free(THEIRS, pair.other)]
        better, worse = sum(e >= 1 for _, e in met), sum(e <= -1 for _, e in met)
        if len(met) < least or abs(better - worse) < lead * len(met):
            return None
        good = better > worse
        return Reason(
            Basis.MET, f"Their team {looks.said}. Of the {len(met)} most met "
            f"heroes who would fit that, it did clearly {'better' if good else 'worse'} "
            f"against {max(better, worse)}. What they will pick is a guess.",
            points if good else -points, sample=min(pair.win.sample for pair, _ in met),
            day=met[0][0].win.date, source=self.seen.players,
            brief=f"{'Good' if good else 'Weak'} against how they seem to play")

    # Everything else: it only decides between heroes with evidence

    def _order(self, joined: bool) -> list[Reason]:
        found = []
        if self.protected:
            text = f"This is your {PLACES.get(self.place, self.place)} pick, with Ban Protection"
            found.append(Reason(
                Basis.RULE, f"{text}, so it is a safe place for half of a combination." if joined
                else f"{text}.", 1 if joined else 0))
        if self.table.places[THEIRS] == 0:
            found.append(Reason(
                Basis.RULE, "The opponent has all five picks, so nobody can be picked against it."))
        return found

    def _shape(self, hero: str, loses: bool) -> list[Reason]:
        """What it is in a team. A style decides between heroes who are near each other, so it
        adds nothing to one whose results speak against it."""
        known = self.roles.of(hero)
        findings = {finding.role: finding.why for finding in known}
        found = []
        filled = [(need, role) for need in self.gaps for role in need.roles if role in findings]
        if filled:
            need, role = filled[0]
            found.append(Reason(
                Basis.FACT, f"Brings {need.name}, which your team lacks: {role}.", 1,
                why=findings[role], plain=f"You still need {said_plainly(need, known)}"))
        elif findings:
            found.append(Reason(Basis.FACT, f"Role: {listed(findings)}.",
                                why=" ".join(findings.values())))
        roles = frozenset(findings)
        fits = [(style, text, fitting_plainly(style, roles, self.lacking))
                for style in Playstyle if style in self.styles
                and (text := fitting(style, roles, self.lacking))]
        ruled = self.table.warfare.styles() if self.table.warfare else {}
        for (style, text, plain), points in zip(fits, (*STYLE, *[0] * len(fits)), strict=False):
            if loses:
                text, points = f"{text} Its results speak against it, so that counts nothing.", 0
            elif points and (change := ruled.get(style)):
                points += 1 if change.helps else -1
                text += f" {change.text}, under this Warfare Rule."
            found.append(Reason(Basis.STYLE, text, points,
                                plain=found[0].plain if filled else plain))
        return found

    def _skills(self, hero: str) -> tuple[list[Reason], list[Reason]]:
        """What its skills and passives do with those of both teams, for it and against it."""
        seen, both, found = self.seen, self.roles.interplay, []
        field = self.roles.field((*self.mine, hero), self.theirs)
        for enemy in self.theirs:
            went = seen.went(seen.matchup(hero, enemy))
            found += [(both.reacts(hero, enemy, field), 1, went, enemy),
                      (both.reacts(enemy, hero, field), -1, went, enemy)]
        for link, loser, by in both.lost(field, hero):
            other = by if loser == hero else loser
            if field.own[other]:
                found.append((link, -1, seen.went(seen.pair(hero, other)), other))
            else:
                found.append((link, -1 if loser == hero else 1,
                              seen.went(seen.matchup(hero, other)), other))
        for ally in self.mine:
            if links := both.beside(hero, ally, self.mine, self.theirs):
                went = seen.went(seen.pair(hero, ally))
                found += [(link, 1, went, ally) for link in links]
        if stopped := self._breaks_chain(hero):
            found.append((stopped, 1, None, stopped.owner))
        return weighed(found)

    @cached_property
    def _their_chain(self) -> tuple[str, str] | None:
        """Who of theirs brings whom a turn right at the start, if none of mine stops it yet."""
        return first_helped(sequence(*self._sides(())))

    def _sides(self, more: tuple[str, ...]) -> tuple:
        field = self.roles.field((*self.mine, *more), self.theirs)
        return field.theirs, field.mine

    def _breaks_chain(self, hero: str) -> Link | None:
        """Whether their plan for the start no longer works with this hero against it."""
        if len(self.theirs) < 2 or not (chain := self._their_chain):
            return None
        if first_helped(sequence(*self._sides((hero,)))) == chain:
            return None
        giver, helped = map(self.name, chain)
        return Link(f"With it, {helped} no longer acts right after {giver}.", "", 3,
                    fitted(f"Stops {giver} from setting off {helped}",
                           f"Stops {helped} from acting at once", "Breaks their start"), chain[1])

    def _weak_element(self, hero: str) -> Reason | None:
        """A small risk for whoever has to hit. Counted matches hold it already, so it counts only
        where there are none against that enemy."""
        facts = self.roles.hero(hero)
        if facts is None or not self.roles.set(hero) & HAVE_TO_HIT:
            return None
        found = [enemy for enemy in self.theirs if (other := self.roles.hero(enemy))
                 and weak_element(facts, other)]
        if not found:
            return None
        new = any(self.seen.matchup(hero, enemy, clear=False) is None for enemy in found)
        who = listed(map(self.name, found))
        return Reason(Basis.FACT, f"Weak element against {who}. {WEAK_ELEMENT}" + (
            "" if new else " The counted matches hold that already."), -1 if new else 0,
            brief=f"Weak element against {who}")

    def _speed(self, hero: str) -> list[Reason]:
        entry = self.table.situation.roster.get(hero)
        if entry is None or entry.speed is None:
            return []
        faster = [self.name(other) for other in self.mine
                  if (own := self.table.situation.roster.get(other)) and own.speed
                  and certainly_faster(own.speed, entry.speed)]
        order = f" In your team {listed(faster)} would move before it." if faster else ""
        return [Reason(Basis.FACT, f"You entered {entry.speed} Speed for it.{order}")]

    def _first_turn(self, hero: str) -> Reason | None:
        """Whether the race for the first turn is usually lost, as others build the opponent's
        openers and with the Speed of the player's own. That is against a hero whose skill is
        made for the first turn, and for one who can take a hit. Counted matches between two
        heroes know only average builds, so this is told beside them and counts little. A habit
        of others: it never supports a hero by itself."""
        if self.table.builds is None or not self.theirs:
            return None
        roles, name = self.roles.set(hero), self.name
        if Role.OPENER in roles:
            if lost := self._outrun(hero):
                facts = self.roles.hero(hero)
                move = opening_move(facts) if facts else None
                late = f", so skill {move[0]}, which {move[1]}, comes second" if move else ""
                return Reason(
                    Basis.MET, f"{name(lost.enemy)} is usually faster than your {name(hero)} "
                    f"({lost.often}){late}.", OUTRUN[0], (lost.enemy,),
                    why=lost.why, sample=lost.sample, day=lost.day, source=lost.league,
                    brief=f"Usually slower than {name(lost.enemy)}")
        elif roles & {Role.TANK, Role.BRUISER}:
            if self._start_lost and (lost := self._start_lost[1]):
                return Reason(
                    Basis.MET, f"Need not go first. {name(lost.enemy)} is usually faster "
                    f"than your {name(self._start_lost[0])} ({lost.often}).", OUTRUN[1],
                    (lost.enemy,), why=lost.why, sample=lost.sample, day=lost.day,
                    source=lost.league, brief=f"Need not outrun {name(lost.enemy)}")
        return None

    def _outrun(self, hero: str) -> Faster | None:
        """The opponent's opener who is most often faster than this hero of the player."""
        entry = self.table.situation.roster.get(hero)
        if entry is None or not entry.speed:
            return None
        found = [faster for enemy in self.theirs if Role.OPENER in self.roles.set(enemy)
                 and (faster := self.table.builds.faster(entry.speed, enemy)) and faster.usually]
        return max(found, key=lambda faster: (faster.least, faster.enemy), default=None)

    @cached_property
    def _start_lost(self) -> tuple[str, Faster | None] | None:
        """The player's fastest opener, picked or still to be had, and who outruns it."""
        roster = self.table.situation.roster
        ready = [one for one in self.mine if Role.OPENER in self.roles.set(one)] or [
            one for one in self.table.candidates() if Role.OPENER in self.roles.set(one)]
        speeds = {one: roster[one].speed for one in ready if one in roster and roster[one].speed}
        if not speeds:
            return None
        fastest = max(speeds, key=lambda one: (speeds[one], one))
        return fastest, self._outrun(fastest)

    def _unknown(self, hero: str, reasons: list[Reason], risks: list[Reason]) -> tuple[str, ...]:
        found = []
        touched = {other for r in (*reasons, *risks) for other in r.heroes}
        silent = [enemy for enemy in self.theirs if enemy not in touched]
        if silent:
            found.append(f"How it does against {listed(map(self.name, silent))}.")
        if not self.roles.of(hero):
            found.append("Its role in a team.")
        if self.seen.pairings and not self.seen.record(hero):
            found.append(f"Its overall results: too few matches among {self.seen.players.lower()}.")
        entry = self.table.situation.roster.get(hero)
        if entry is None or entry.speed is None:
            found.append("Your Speed on it: you have not entered it.")
        return tuple(found)
