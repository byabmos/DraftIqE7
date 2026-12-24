"""Whom to ban, before the picks and at the end, and whom the opponent may ban."""

from dataclasses import replace

from draftiqe7.coach.evidence import OFTEN, Library, Observations, capped, listed, reviewed, weight
from draftiqe7.coach.model import Basis, Likely, Reason, Suggestion
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Kind, Side
from draftiqe7.knowledge.entries import Kind as Entry
from draftiqe7.stats.book import Figure

MOST_REVIEWED = 6  # points a pre-ban can get for all the heroes it would protect
WIDELY = 5  # so many clear matchups against the player's heroes count twice
MINE, THEIRS = Side.MINE, Side.THEIRS
NO_WEAKNESS = Reason(Basis.FACT, "Nothing on record speaks against this ban. That does not mean "
                                 "that nothing does.")


def share(figure: Figure) -> str:
    """A share with what it rests on, or that nobody says."""
    return f"{figure.value:.0%} of " + (
        f"{figure.sample:,} " if figure.sample else "(number of battles unknown) ")


class BanJudge:
    def __init__(self, table: Table, library: Library, seen: Observations) -> None:
        self.table, self.library, self.seen, self.name = table, library, seen, seen.name
        gone = table.draft.pre_banned()
        self.pool = [hero for hero in sorted(table.pool) if hero not in gone]

    # Before the picks

    def pre_bans(self, heroes: list[str]) -> list[Suggestion]:
        """Only heroes the rules allow. One the opponent has pre-banned too is no worse."""
        return [self.pre_ban(hero)
                for hero in self.table.draft.legal(Kind.PRE_BAN, MINE, heroes)]

    def pre_ban(self, hero: str) -> Suggestion:
        pool, name, seen = set(self.pool), self.name, self.seen
        reasons, risks, hit_before = [], [], set()
        room = MOST_REVIEWED
        for item in self.library.does.get(hero, ()):
            entry = item.entry
            hit = [mine for mine in entry.against if mine in pool]
            if entry.kind is not Entry.COUNTER or not hit:
                continue
            others = [other for other in entry.heroes if other != hero]
            new = [mine for mine in hit if mine not in hit_before]
            hit_before.update(new)
            points = min(room, len(new) * (1 if others else weight(item)))
            room -= points
            with_whom = f"Together with {listed(map(name, others))} it counters" if others else (
                "Counters")
            reasons.append(reviewed(
                item, f"{with_whom} {listed(map(name, hit))}, whom you have ready.", points, hit))
        reasons += self._wide(hero, pool)
        often = seen.hero(hero)
        if reasons and often and often.pick.value >= OFTEN:
            reasons.append(Reason(
                Basis.OBSERVED, f"You are likely to meet it: picked in {share(often.pick)}"
                f"matches of {seen.players.lower()}.", 1 if often.pick.sample else 0,
                sample=often.pick.sample,
                day=often.pick.date, source=seen.players))
        if hero in pool:
            risks.append(Reason(
                Basis.RULE, "You have it ready yourself, and a pre-ban takes it from both sides.",
                -1))
        for item in self.library.against.get(hero, ()):
            if pool.issuperset(item.entry.heroes):
                risks.append(reviewed(
                    item, f"You have an answer ready: {listed(map(name, item.entry.heroes))}.",
                    -1, item.entry.heroes))
                break
        unknown = ["Whether the opponent owns or wants it."]
        if hero not in self.library.heroes:
            unknown.append("Whether you have an answer: no reviewed entry names it.")
        return Suggestion(hero, _sorted(reasons), tuple(risks) or (NO_WEAKNESS,), tuple(unknown),
                          not_reviewed=self._waiting(hero, pool))

    def _wide(self, hero: str, pool: set[str]) -> list[Reason]:
        """Its counted matches against the player's ready heroes, in one reason."""
        met = [pair for pair in self.seen.matchups(hero) if pair.other in pool]
        won = [pair for pair in met if pair.gap > 0 and self.seen.clear(pair)]
        if not won:
            return []
        best = max(won, key=lambda pair: (pair.gap, pair.other))
        text = f"Against your {self.name(best.other)} it"
        reason = self.seen.reason(best, text, 2 if len(won) >= WIDELY else 1)
        if len(won) > 1:
            reason = replace(
                reason, text=f"{reason.text} It did clearly better than expected against "
                f"{len(won)} of the {len(met)} ready heroes of yours it was counted with.",
                heroes=tuple(pair.other for pair in won))
        return [reason]

    def likely_pre_bans(self, most: int = 6) -> tuple[Likely, ...]:
        """What is pre-banned most in the chosen group. It shows habits, not strength."""
        ranking = self.seen.pre_bans()
        found = []
        for hero, figure in ranking:
            if len(found) == most or figure.value < OFTEN:
                break
            if self.table.draft.legal(Kind.PRE_BAN, THEIRS, [hero]):
                ready = hero in self.table.pool
                found.append(Likely(hero, (Reason(
                    Basis.OBSERVED, f"Pre-banned in {share(figure)}matches of "
                    f"{self.seen.players.lower()}." + (
                        " You have it ready, so plan without it." if ready else ""),
                    1, sample=figure.sample, day=figure.date, source=self.seen.players),), ready))
        return tuple(found)

    # After the picks

    def final_bans(self, by: Side) -> list[Suggestion]:
        """Every hero this side may ban; the protected pick is never among them."""
        targets = self.table.draft.legal(Kind.FINAL_BAN, by, self.table.picks[by.other])
        return [self.final_ban(hero, by) for hero in targets]

    def final_ban(self, hero: str, by: Side) -> Suggestion:
        """What its team would lose without it."""
        draft, name, seen = self.table.draft, self.name, self.seen
        team = draft.picks(by.other)
        facing = draft.lineup(by)
        your, their = ("your", "their") if by is MINE else ("the opponent's", "your")
        reasons, risks, done = [], [], set()
        for item in self.library.does.get(hero, ()):
            entry = item.entry
            if not set(entry.heroes) <= set(team):
                continue
            others = [other for other in entry.heroes if other != hero]
            together = f" together with {listed(map(name, others))}" if others else ""
            if entry.kind is Entry.COUNTER:
                hit = [enemy for enemy in entry.against if enemy in facing]
                new = [enemy for enemy in hit if enemy not in done]
                done.update(new)
                if hit:
                    reasons.append(reviewed(
                        item, f"Counters {your} {listed(map(name, hit))}{together}.",
                        weight(item) * len(new), hit))
            else:
                reasons.append(reviewed(
                    item, f"Without it {their} combination with {listed(map(name, others))} "
                    "falls apart.", weight(item), others))
        for item in self.library.against.get(hero, ()):
            if set(item.entry.heroes) <= set(facing):
                risks.append(reviewed(
                    item, f"{listed(map(name, item.entry.heroes))} already "
                    f"{'answers' if len(item.entry.heroes) == 1 else 'answer'} it.",
                    -weight(item) if not risks else 0, item.entry.heroes))
        better, worse = [], []
        for enemy in facing:
            if pair := seen.matchup(hero, enemy):
                good = pair.gap > 0
                (better if good else worse).append(seen.reason(
                    pair, f"Against {your} {name(enemy)} it", 1 if good else -1))
        for ally in team:
            pair = seen.pair(hero, ally) if ally != hero else None
            if pair and pair.gap > 0:
                better.append(seen.reason(pair, f"With {name(ally)} the team", 1))
        reasons += capped(better)
        risks += capped(worse)
        if (stats := seen.hero(hero)) and stats.ban and not stats.rare:
            reasons.append(Reason(
                Basis.OBSERVED, f"Banned after {share(stats.ban)}picks among "
                f"{seen.players.lower()}.", 0,
                sample=stats.ban.sample, day=stats.ban.date, source=seen.players))
        touched = {other for r in (*reasons, *risks) for other in r.heroes}
        silent = [enemy for enemy in facing if enemy not in touched]
        unknown = [f"How it does against {listed(map(name, silent))}."] if silent else []
        return Suggestion(hero, _sorted(reasons), tuple(risks) or (NO_WEAKNESS,), tuple(unknown),
                          not_reviewed=self._waiting(hero, {*team, *facing} - {hero}))

    def likely_final_bans(self) -> tuple[Likely, ...]:
        """The player's heroes the opponent has a reason to ban, the clearest first."""
        found = []
        for judged in self.final_bans(THEIRS):
            stats = self.seen.hero(judged.hero)
            often = stats.ban.value if stats and stats.ban and stats.ban.sample else 0.0
            # What supports the ban, and how often it is made; the rest is only shown to them.
            reasons = tuple(r for r in judged.reasons if r.points > 0 or (
                r.basis is Basis.OBSERVED and not r.heroes))
            if judged.supported or often >= OFTEN:
                found.append(((judged.order, often), Likely(judged.hero, reasons, True)))
        found.sort(key=lambda entry: entry[0], reverse=True)
        return tuple(likely for _, likely in found)

    def _waiting(self, hero: str, others: set[str]) -> tuple[str, ...]:
        return tuple(item.entry.claim for item in self.library.waiting.get(hero, ())
                     if others & set(item.entry.named))


def _sorted(reasons: list[Reason]) -> tuple[Reason, ...]:
    return tuple(sorted(reasons, key=lambda r: (-r.points, list(Basis).index(r.basis))))
