"""Judging one hero as the player's next pick."""

import math
from dataclasses import replace

from draftiqe7.coach.cover import OPEN_THREAT, Cover
from draftiqe7.coach.evidence import (
    FIELD,
    MIN_BATTLES,
    WEIGHT,
    Library,
    Observations,
    beyond_chance,
    hits_own_side,
    listed,
    once,
    reviewed,
    split,
    tempered,
    weight,
)
from draftiqe7.coach.model import EVIDENCE, Basis, Reason, Suggestion
from draftiqe7.coach.shape import STYLE_NAMES, VERSATILE, WANTED, Roles, missing
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.entries import Confidence, Kind
from draftiqe7.roster import Playstyle

MINE, THEIRS = Side.MINE, Side.THEIRS
MOST_STYLE = 2  # points playstyles can add
# How rarely a hero is the very first pick, as a share of its own picks, and what that costs
# for the first pick of the draft. A hero taken without regard to order would be at 10%.
SELDOM_OPENED = ((0.02, -6), (0.05, -3))
PLACES = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}


class PickJudge:
    def __init__(self, table: Table, library: Library, seen: Observations, roles: Roles) -> None:
        self.table, self.library, self.seen, self.roles = table, library, seen, roles
        self.name = seen.name
        self.mine, self.theirs = table.picks[MINE], table.picks[THEIRS]
        self.gaps = missing(self.mine, roles) if len(self.mine) >= 2 else ()
        self.place = len(self.mine) + 1
        self.protected = self.place in (table.draft.rules["protected_picks"].value or [])
        self.styles = table.situation.playstyles
        self.cover = Cover(table, library, seen)

    def judge(self, hero: str) -> Suggestion:
        self._shares = self._adds(hero)
        reasons, risks = self._reviewed(hero)
        joined = any(r.points > 0 and r.heroes and set(r.heroes) <= set(self.mine)
                     for r in reasons)
        better, worse = self._observed(hero)
        reasons = once(reasons + better, self.seen)
        risks = once(risks + worse, self.seen) + self._exposed(hero)
        if habit := self._seldom_opened(hero):
            risks.append(habit)
        if not self.mine and not self.theirs:
            reasons += self._partners_ready(hero)
        if not self.theirs and (field := self._open_field(hero)):
            (reasons if field.points >= 0 else risks).append(field)
        reasons += self._order(joined)
        reasons += self._shape(hero)
        reasons += self._speed(hero)
        reasons = self._for_the_team(hero, reasons)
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
        new = sorted((h for h in held if not h.answers), key=lambda h: -len(h.beats))
        spare = [h for h in held if len(h.answers) == 1]
        if new:
            first, others = new[0], [self.name(h.enemy) for h in new[1:]]
            who = self.name(first.enemy)
            text = f"Nobody of yours answers {who} yet" + (
                f", who beats {listed(map(self.name, first.beats))}" if first.beats else "")
            text += f". {self.name(hero)} does" + (
                f", and {listed(others)} too." if others else ".")
            return [*reasons, self._leading(
                first.enemy, text, f"First answer to {listed([who, *others])}", reasons,
                OPEN_THREAT if first.open_threat else 0)]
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
        if record := self.seen.record(judged.hero):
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
                    "" if absent else f"With {listed(map(name, others))}"))
        if opens:
            item, _ = opens[0]
            partners = list(dict.fromkeys(other for _, others in opens for other in others))
            reasons.append(reviewed(
                item, f"Can still be combined with {listed(map(name, partners[:3]))}, whom you "
                "have ready.", 0 if self.mine or self.theirs else 1, partners[:3]))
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
        # Before the opponent has anybody, the whole field is weighed instead.
        feared = [pair for pair in self.seen.feared(hero) if table.free(THEIRS, pair.other)
                  ] if self.theirs else []
        if feared:
            worst = min(feared, key=lambda pair: (beyond_chance(pair), pair.other))
            found.append(replace(self.seen.reason(
                worst, f"The opponent can still pick {name(worst.other)}. Against that hero it"),
                points=-2, effect=0.0, brief=f"{name(worst.other)} can still answer"))
        found.sort(key=lambda reason: reason.points)
        return [found[0], *(replace(r, points=0) for r in found[1:2])] if found else []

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

    # Counted matches

    def _observed(self, hero: str) -> tuple[list[Reason], list[Reason]]:
        """Clearly better and clearly worse results than expected."""
        seen = self.seen
        found = [(seen.matchup(hero, enemy), f"Against {self.name(enemy)} it")
                 for enemy in self.theirs]
        found += [(seen.pair(hero, ally), f"With {self.name(ally)} the team")
                  for ally in self.mine]
        found = [seen.reason(pair, text) for pair, text in found if pair]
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
        """An observed answer counts by what it adds to the team. Partners always count."""
        share = self._shares.get(reason.heroes[0], 1.0) if reason.effect > 0 else 1.0
        return reason if share == 1 else replace(
            reason, points=math.ceil(reason.points * share), effect=reason.effect * share)

    def _partners_ready(self, hero: str) -> list[Reason]:
        """For the very first pick, when there is nobody yet to fit or to answer."""
        pairs = [pair for pair in self.seen.partners(hero)
                 if pair.other in self.table.pool and self.table.free(MINE, pair.other)]
        if not pairs:
            return []
        best = max(pairs, key=lambda pair: (beyond_chance(pair), pair.other))
        more = f" {len(pairs) - 1} more of your ready heroes did well with it." if pairs[1:] else ""
        reason = self.seen.reason(
            best, f"With {self.name(best.other)}, whom you have ready, the team")
        return [replace(reason, text=reason.text + more, points=min(2, reason.points))]

    def _open_field(self, hero: str) -> Reason | None:
        """Before the opponent has anybody: how it does against those one is likely to meet."""
        seen = self.seen
        pairs = [pair for enemy in seen.popular(FIELD) if self.table.free(THEIRS, enemy)
                 and enemy != hero and (pair := seen.matchup(hero, enemy, clear=False))]
        if len(pairs) < FIELD // 2:
            return None
        effects = [seen.effect(pair) if seen.clear(pair) else 0.0 for pair in pairs]
        better, worse = sum(e >= 1 for e in effects), sum(e <= -1 for e in effects)
        share = (better - worse) / len(pairs)
        size = 4 if abs(share) >= 0.3 else 2 if abs(share) >= 0.1 else 0
        return Reason(
            Basis.OBSERVED, f"The opponent can still pick anybody. Of the {len(pairs)} most met "
            f"heroes it was counted against, it did clearly better against {better} and clearly "
            f"worse against {worse}.", size if share > 0 else -size,
            sample=min(pair.win.sample for pair in pairs), day=pairs[0].win.date,
            source=seen.players, effect=sum(effects) / len(pairs),
            brief=f"Better against {better} of the {len(pairs)} most met")

    # Everything else: it only decides between heroes with evidence

    def _order(self, joined: bool) -> list[Reason]:
        found = []
        if self.protected:
            text = (f"This is your {PLACES.get(self.place, self.place)} pick, which the opponent "
                    "cannot ban at the end")
            found.append(Reason(
                Basis.RULE, f"{text}, so it is a safe place for half of a combination." if joined
                else f"{text}.", 1 if joined else 0))
        if self.table.places[THEIRS] == 0:
            found.append(Reason(
                Basis.RULE, "The opponent has all five picks, so nobody can be picked against it."))
        return found

    def _shape(self, hero: str) -> list[Reason]:
        findings = {finding.role: finding.why for finding in self.roles.of(hero)}
        found = []
        filled = [(need, role) for need in self.gaps for role in need.roles if role in findings]
        if filled:
            need, role = filled[0]
            found.append(Reason(
                Basis.FACT, f"Brings {need.name}, which your team lacks: {role}.", 1,
                why=findings[role]))
        elif findings:
            found.append(Reason(Basis.FACT, f"Role: {listed(findings)}.",
                                why=" ".join(findings.values())))
        fits = []
        for style in Playstyle:
            if style not in self.styles:
                continue
            wanted = [role for role in WANTED.get(style, ()) if role in findings]
            if wanted:
                fits.append(f"{STYLE_NAMES[style]} asks for this role: {listed(wanted)}.")
            elif style is Playstyle.STANDARD and filled:
                fits.append("Standard asks to cover your team's gaps.")
            elif style is Playstyle.FLEXIBLE and len(findings) >= VERSATILE:
                fits.append(f"Flexible asks for heroes with several roles; it has {len(findings)}.")
        return found + [Reason(Basis.STYLE, text, int(place < MOST_STYLE))
                        for place, text in enumerate(fits)]

    def _speed(self, hero: str) -> list[Reason]:
        entry = self.table.situation.roster.get(hero)
        if entry is None or entry.speed is None:
            return []
        faster = [self.name(other) for other in self.mine
                  if (own := self.table.situation.roster.get(other)) and own.speed
                  and own.speed > entry.speed]
        order = f" In your team {listed(faster)} would move before it." if faster else ""
        return [Reason(Basis.FACT, f"You entered {entry.speed} Speed for it.{order}")]

    def _unknown(self, hero: str, reasons: list[Reason], risks: list[Reason]) -> tuple[str, ...]:
        found = []
        touched = {other for r in (*reasons, *risks) for other in r.heroes}
        silent = [enemy for enemy in self.theirs if enemy not in touched]
        if silent:
            found.append(f"How it does against {listed(map(self.name, silent))}.")
        if not self.roles.of(hero):
            found.append("Its role in a team.")
        entry = self.table.situation.roster.get(hero)
        if entry is None or entry.speed is None:
            found.append("Your Speed on it: you have not entered it.")
        return tuple(found)
