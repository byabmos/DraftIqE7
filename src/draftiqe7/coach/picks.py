"""Judging one hero as the player's next pick."""

from dataclasses import replace

from draftiqe7.coach.evidence import Library, Observations, capped, listed, reviewed, weight
from draftiqe7.coach.model import Basis, Reason, Suggestion
from draftiqe7.coach.shape import STYLE_NAMES, VERSATILE, WANTED, Roles, missing
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.entries import Kind
from draftiqe7.roster import Playstyle

MINE, THEIRS = Side.MINE, Side.THEIRS
MOST_STYLE = 2  # points playstyles can add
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

    def judge(self, hero: str) -> Suggestion:
        reasons, risks = self._reviewed(hero)
        joined = any(r.points > 0 and r.heroes and set(r.heroes) <= set(self.mine)
                     for r in reasons)
        better, worse = self._observed(hero)
        reasons += better
        risks += worse
        if not self.mine and not self.theirs:
            reasons += self._partners_ready(hero)
        reasons += self._order(joined)
        reasons += self._shape(hero)
        reasons += self._speed(hero)
        risks = sorted(risks, key=lambda r: r.points)
        reasons.sort(key=lambda r: (-r.points, list(Basis).index(r.basis)))
        return Suggestion(
            hero, tuple(reasons), tuple(risks), self._unknown(hero, reasons, risks),
            not_reviewed=tuple(item.entry.claim for item in self.library.waiting.get(hero, ())
                               if set(item.entry.named) & {*self.mine, *self.theirs}))

    def completed(self, judged: Suggestion) -> Suggestion:
        """The same with a weakness named, or the plain word that none is on record.

        Only for the few that are shown: it looks through everything counted about a hero.
        """
        if record := self.seen.record(judged.hero):
            judged = replace(judged, reasons=(*judged.reasons, record))
        if judged.risks:
            return judged
        limits = [Reason(Basis.REVIEWED, limit) for r in judged.reasons if r.points > 0
                  for limit in r.watch[:1]]
        lost = [pair for pair in self.seen.matchups(judged.hero)
                if pair.gap < 0 and self.seen.clear(pair)
                and self.table.free(THEIRS, pair.other)]
        if lost:  # the one with the most matches comes first
            limits.append(self.seen.reason(
                lost[0], f"The opponent can still pick {self.name(lost[0].other)}. Against that "
                "hero it"))
        return replace(judged, risks=tuple(limits) or (Reason(
            Basis.FACT, "No weakness is on record. That does not mean there is none."),))

    # Reviewed knowledge

    def _reviewed(self, hero: str) -> tuple[list[Reason], list[Reason]]:
        table, name = self.table, self.name
        left = table.places[MINE] - 1  # picks after this one
        reasons, opens = [], []
        done: set[str] = set()  # each enemy and each partner counts once, by the best entry
        for item in self.library.does.get(hero, ()):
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
                    reasons.append(reviewed(
                        item, f"Answers {listed(map(name, hit))}{together}.{later}",
                        full * len(new), (*hit, *others)))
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
                    full if new else 0, others))
        if opens:
            item, _ = opens[0]
            partners = list(dict.fromkeys(other for _, others in opens for other in others))
            reasons.append(reviewed(
                item, f"Can still be combined with {listed(map(name, partners[:3]))}, whom you "
                "have ready.", 1, partners[:3]))
        return reasons, self._countered(hero)

    def _countered(self, hero: str) -> list[Reason]:
        """What reviewed entries say against it. A counter nobody has picked costs nothing:
        otherwise the heroes the library knows best would always come last."""
        table, name = self.table, self.name
        found, done, open_ones = [], set(), []
        for item in self.library.against.get(hero, ()):
            heroes = item.entry.heroes
            absent = [enemy for enemy in heroes if enemy not in self.theirs]
            if not absent:
                new = not done & set(heroes)
                done.update(heroes)
                found.append(reviewed(
                    item, f"{listed(map(name, heroes))} of the opponent "
                    f"{'counters' if len(heroes) == 1 else 'counter'} it.",
                    -weight(item) if new else 0, heroes))
            elif table.can_complete(THEIRS, absent, table.places[THEIRS]):
                open_ones.append((item, heroes))
        for item, heroes in open_ones[:2]:
            found.append(reviewed(
                item, f"The opponent can still answer with {listed(map(name, heroes))}.",
                0, heroes))
        return found

    # Counted matches

    def _observed(self, hero: str) -> tuple[list[Reason], list[Reason]]:
        """Clearly better and clearly worse results than expected."""
        seen, better, worse = self.seen, [], []
        found = [(seen.matchup(hero, enemy), f"Against {self.name(enemy)} it")
                 for enemy in self.theirs]
        found += [(seen.pair(hero, ally), f"With {self.name(ally)} the team")
                  for ally in self.mine]
        for pair, text in found:
            if pair and pair.gap > 0:
                better.append(seen.reason(pair, text, 1))
            elif pair:
                worse.append(seen.reason(pair, text, -1))
        named = seen.named(hero, self.mine)
        return capped(better) + ([named] if named else []), capped(worse)

    def _partners_ready(self, hero: str) -> list[Reason]:
        """For the very first pick, when there is nobody yet to fit or to answer."""
        pairs = [pair for pair in self.seen.partners(hero)
                 if pair.other in self.table.pool and self.table.free(MINE, pair.other)]
        if not pairs:
            return []
        best = pairs[0]  # the one with the most matches
        more = f" {len(pairs) - 1} more of your ready heroes did well with it." if pairs[1:] else ""
        reason = self.seen.reason(
            best, f"With {self.name(best.other)}, whom you have ready, the team", 1)
        return [replace(reason, text=reason.text + more)]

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
