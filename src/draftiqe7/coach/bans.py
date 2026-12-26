"""Whom to ban, before the picks and at the end, and whom the opponent may ban."""

from collections.abc import Iterable
from dataclasses import replace

from draftiqe7.coach.evidence import (
    MIN_BATTLES,
    MOST_OBSERVED,
    OFTEN,
    OWN_STEP,
    STEPS,
    Library,
    Observations,
    beyond_chance,
    fitted,
    listed,
    once,
    reviewed,
    split,
    tempered,
    weight,
)
from draftiqe7.coach.interplay import weighed
from draftiqe7.coach.model import Basis, Likely, Reason, Suggestion
from draftiqe7.coach.shape import STYLE_NAMES, Roles, broken_plainly, style_groups
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Kind, Side
from draftiqe7.knowledge.entries import Kind as Entry
from draftiqe7.stats.book import Figure, PairStats

MOST_REVIEWED = 6  # points a pre-ban can get for all the heroes it would protect
WORTH = STEPS[-1][0]  # from this effect on a matchup is worth counting
# From so many points of win rate above the average on, what a hero wins against everybody counts
# for a pre-ban, one point for each step of it, up to a limit.
FAR_ABOVE, MOST_ANYWAY = 4.0, 9
# How far this opponent is taken to pre-ban like those who were counted. Nobody knows, so it is not
# the whole of it, and a hero who beats everybody is not left open for sure.
LIKE_THEM = 2 / 3
MANY = 4  # of the player's heroes beaten, from which a headline no longer names one
ENOUGH = 10  # matchups with the player's heroes, before their share says something
PARTS = ((0.5, 6), (0.25, 4), (0.1, 2))  # part of them that do clearly worse, and its points
# The same for the heroes a chosen playstyle rests on. They come first, so it counts more.
STYLE_PARTS = ((0.5, 8), (0.25, 5), (0.1, 2))
STYLE_ENOUGH = 3  # heroes of the style, before their share says something
STYLE_ALSO = 1  # for each further chosen style that it breaks as well
# At the end: how many of my heroes who carry the style it clearly beats, and what that adds.
STYLE_CARRIERS = ((2, 3), (1, 1))
# Share of matches in which a hero is picked or pre-banned, and what that adds.
MET = ((0.6, 6), (0.3, 4), (0.1, 2), (0.05, 0), (0.02, -2), (0.0, -4))
# Part of my ready heroes whom its passive would punish or hold back, where no counted matches say
# how they do against it, and what that adds. Less than any clear result.
SKILL_PARTS = ((0.5, 2), (0.25, 1))
MINE, THEIRS = Side.MINE, Side.THEIRS
NO_WEAKNESS = Reason(Basis.FACT, "Nothing on record speaks against this ban. That does not mean "
                                 "that nothing does.", brief="Nothing is on record against it")


TWICE = "Often banned by the other side too"
NOTHING_CLEAR = "Nothing clear on record"
NO_REASON = Reason(Basis.FACT, "Nothing on record speaks for this ban.")


def share(figure: Figure) -> str:
    """A share with what it rests on, or that nobody says."""
    return f"{figure.value:.0%} of " + (
        f"{figure.sample:,} " if figure.sample else "(number of battles unknown) ")


class BanJudge:
    def __init__(self, table: Table, library: Library, seen: Observations, roles: Roles) -> None:
        self.table, self.library, self.seen, self.name = table, library, seen, seen.name
        gone = table.draft.pre_banned() | table.draft.barred().keys()  # also by earlier rounds
        self.pool = [hero for hero in sorted(table.pool) if hero not in gone]
        styles = table.situation.playstyles
        self._groups = [group for group in style_groups(styles, self.pool, roles)
                        if len(group[2]) >= STYLE_ENOUGH]
        self._carriers = style_groups(styles, table.draft.lineup(MINE), roles)
        self._interplay, self._roles = roles.interplay, roles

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
            worth = [tempered(item, self.seen, mine) for mine in new]
            points = min(room, sum(1 if others else points for points, _ in worth))
            room -= points
            with_whom = f"Together with {listed(map(name, others))} it counters" if others else (
                "Counters")
            reasons.append(reviewed(
                item, f"{with_whom} {listed(map(name, hit))}, whom you have ready."
                + "".join(said for _, said in worth[:1]), points, hit,
                plain=self._strong_against(hit)))
        met = [pair for pair in seen.matchups(hero)
               if pair.other in pool and pair.win.sample >= MIN_BATTLES]
        beaten = [pair for pair in met if seen.clear(pair) and seen.effect(pair) >= WORTH]
        reasons = once(reasons + self._beaten(beaten, len(met)), seen)
        reasons += self._wins(met, sum(r.points for r in reasons if r.effect))
        reasons += self._strong_anyway(hero)
        reasons += self._breaks_style(hit_before | {pair.other for pair in beaten})
        if reasons:
            (reasons if (habit := self._met(hero)) and habit.points >= 0 else risks).extend(
                [habit] if habit else [])
        answers = self._answers(hero, pool, met)
        if answers:
            risks.append(answers)
        if (answers is None or answers.points > -2) and len(met) >= ENOUGH and any(
                reason.points for reason in reasons):
            reasons.append(Reason(
                Basis.OBSERVED, f"No answer in sight: none of the {len(met)} ready heroes of yours "
                "it was counted with did clearly better against it.", 2,
                plain="None of your heroes stands well against it",
                sample=min(pair.win.sample for pair in met), day=met[0].win.date,
                source=seen.players))
        if by_skill := self._punishes(hero, met):
            reasons.append(by_skill)
        if hero in pool:
            first = self.table.draft.first is MINE
            risks.append(Reason(
                Basis.RULE, "You have it ready yourself, and a pre-ban takes it from both sides."
                + ("" if first else " But the opponent picks first and may take it."),
                -4 if first else -2))
        if under := self.table.under_the_rule(hero):
            (reasons if under.points > 0 else risks).append(under)
        if twice := self._banned_twice(hero, reasons):
            risks.append(twice)
        unknown = ["Whether the opponent owns or wants it."]
        if not met and hero not in self.library.heroes:
            unknown.append("Whether you have an answer: nothing on record names one.")
        return Suggestion(hero, _sorted(reasons), tuple(risks) or (NO_WEAKNESS,), tuple(unknown),
                          not_reviewed=self._waiting(hero, pool), headline=_headline(reasons))

    def _strong_anyway(self, hero: str) -> list[Reason]:
        """What it wins against everybody: "worse than expected" says nothing of a hero from whom
        so much is expected. Only for the few who stand far above the rest."""
        record = self.seen.record(hero)
        if record is None or record.effect < FAR_ABOVE:
            return []
        return [replace(record, points=min(MOST_ANYWAY, round(record.effect / OWN_STEP)),
                        overall=False, plain="Wins against most heroes")]

    def left_to_them(self, shown: Iterable[Suggestion]) -> tuple[str, float] | None:
        """The hero who would come first if the other side did not usually ban it as well, and in
        how many matches it is pre-banned. Said, because this opponent may be another one."""
        shown, often = list(shown), [hero for hero, _ in self.seen.pre_bans()]
        found = [(judged.total - sum(r.points for r in judged.risks if r.brief == TWICE),
                  judged.hero) for judged in self.pre_bans(often)]
        if not found or not shown:
            return None
        most, hero = max(found)
        if most <= shown[0].total or hero in [s.hero for s in shown[:2]]:
            return None
        return hero, self.seen.hero(hero).preban.value

    def _banned_twice(self, hero: str, reasons: list[Reason]) -> Reason | None:
        """A ban does nothing where the other side makes it as well. So what speaks for it counts
        less, the more probably they do."""
        often = self.seen.also_banned(hero)
        points = round(LIKE_THEM * often * sum(r.points for r in reasons if r.points > 0))
        if often < OFTEN or not points:
            return None
        found = self.seen.hero(hero)
        return Reason(
            Basis.MET, f"Pre-banned in {found.preban.value:.0%} of the matches of "
            f"{self.seen.players.lower()}, so the other side probably bans it in about "
            f"{often:.0%}, and yours would do nothing.", -points, sample=found.preban.sample,
            day=found.preban.date, source=self.seen.players,
            brief=TWICE)

    def _punishes(self, hero: str, met: list[PairStats]) -> Reason | None:
        """Whose passive many of my ready heroes would set off. Counted matches hold that
        already, so whoever clearly wins or loses against it is left out."""
        told = {pair.other for pair in met if self.seen.went(pair) is not None}
        rest = [one for one in self.pool if one not in told and one != hero]
        if len(rest) < ENOUGH or not (found := self._interplay.punished(hero, rest)):
            return None
        reaction, hit = found
        points = next((points for least, points in SKILL_PARTS
                       if len(hit) / len(rest) >= least), 0)
        if not points:
            return None
        example = reaction.text.format(enemy=self.name(hero), mine=f"your {self.name(hit[0])}")
        many = "no counted matches" if not told else "no clear matches"
        return Reason(
            Basis.SKILLS, f"Its skills punish or hold back {len(hit)} of your {len(rest)} ready "
            f"heroes with {many} against it. {example[:1].upper()}{example[1:]}",
            points, hit, why=reaction.why, brief="Its skills punish many of your heroes",
            plain="Its skills punish many of your heroes")

    def _strong_against(self, hit: list[str], whose: str = "your") -> str:
        names = [self.name(hero) for hero in hit]
        return fitted(f"Strong against {whose} {listed(names)}",
                      f"Strong against {whose} {names[0]}")

    def _breaks_style(self, beaten: set[str]) -> list[Reason]:
        """What it does to the heroes the chosen styles rest on: the style that suffers most, and
        a little for each other one."""
        found = []
        for style, who, heroes in self._groups:
            hit = sorted(beaten & heroes)
            part = len(hit) / len(heroes)
            if points := next((points for least, points in STYLE_PARTS if part >= least), 0):
                found.append((part, style, Reason(
                    Basis.STYLE, f"Breaks {STYLE_NAMES[style]}: it does clearly better against "
                    f"{len(hit)} of your {len(heroes)} ready heroes {who}.", points,
                    tuple(hit), brief=f"Breaks {STYLE_NAMES[style]}",
                    plain=broken_plainly(style, who))))
        if not found:
            return []
        _, worst, first = max(found, key=lambda entry: entry[0])
        others = {style: replace(reason, points=STYLE_ALSO) for _, style, reason in found
                  if style is not worst}
        return [first, *others.values()]

    def _beats_carriers(self, beaten: set[str]) -> list[Reason]:
        """At the end: whom the chosen styles can least live with, by my heroes who carry them."""
        found = []
        for style, who, heroes in self._carriers:
            hit = sorted(beaten & heroes)
            if points := next((points for least, points in STYLE_CARRIERS if len(hit) >= least), 0):
                found.append(Reason(
                    Basis.STYLE, f"{STYLE_NAMES[style]} rests on {listed(map(self.name, hit))} "
                    "here, and it does clearly better against "
                    f"{'both' if len(hit) == 2 else 'all of them' if hit[1:] else 'that hero'}.",
                    points, tuple(hit), brief=f"Breaks {STYLE_NAMES[style]}",
                    plain=broken_plainly(style, who) if hit[1:] else self._strong_against(hit)))
        return sorted(found, key=lambda r: -r.points)[:1]

    def _beaten(self, beaten: list[PairStats], met: int) -> list[Reason]:
        """How many of the player's ready heroes clearly do worse against it, as one reason."""
        if not beaten:
            return []
        part = len(beaten) / met
        points = next((points for least, points in PARTS if part >= least), 0)
        worst = max(beaten, key=lambda pair: (beyond_chance(pair), pair.other))
        reason = self.seen.reason(worst, f"Against your {self.name(worst.other)} it")
        return [replace(
            reason, points=points if met >= ENOUGH else min(2, points),
            text=f"{len(beaten)} of the {met} ready heroes of yours it was counted with did "
            f"clearly worse against it. {reason.text}",
            heroes=tuple(pair.other for pair in beaten),
            plain="Strong against many of your heroes" if len(beaten) >= MANY else
            self._strong_against([worst.other]))]

    def _wins(self, met: list[PairStats], counted: int) -> list[Reason]:
        """Plain results. "Worse than expected" hides a hero who beats nearly everybody,
        since then that is just what the figures expect."""
        average = self.seen.average
        won = [pair for pair in met if average is not None and pair.win.interval[0] > average]
        if len(met) < ENOUGH or not won:
            return []
        part = len(won) / len(met)
        points = 4 if part >= 0.75 else 2 if part >= 0.5 else 0
        return [Reason(
            Basis.OBSERVED, f"It clearly won more often than not against {len(won)} of the "
            f"{len(met)} ready heroes of yours it was counted with.",
            max(0, min(points, MOST_OBSERVED - counted)), tuple(pair.other for pair in won),
            plain="Wins against most of your heroes",
            sample=min(pair.win.sample for pair in won), day=won[0].win.date,
            source=self.seen.players)]

    def _met(self, hero: str) -> Reason | None:
        """A ban is wasted on a hero nobody brings. This says nothing about its strength."""
        found = self.seen.hero(hero)
        if found is None:
            return None
        wanted = found.pick.value + (found.preban.value if found.preban else 0.0)
        # What matters is how surely it comes if nobody bans it, not how often it is seen.
        comes = max(self.seen.opened(hero), found.pick.value)
        points = next(points for least, points in MET if comes >= least)
        counted = found.pick.sample is not None
        often = "Often" if points > 0 else "Seldom" if points < 0 else "Sometimes"
        return Reason(
            Basis.MET, f"{often} met: {'picked or pre-banned' if found.preban else 'picked'} in "
            f"{share(replace(found.pick, value=min(1.0, wanted)))}matches of "
            f"{self.seen.players.lower()}.", points if counted else 0, brief=f"{often} met",
            sample=found.pick.sample, day=found.pick.date, source=self.seen.players)

    def _answers(self, hero: str, pool: set[str], met: list[PairStats]) -> Reason | None:
        """Who of the player's ready heroes deals with it, reviewed or observed."""
        # An approved counter who clearly loses to it all the same is no answer.
        known = [item for item in self.library.against.get(hero, ())
                 if pool.issuperset(item.entry.heroes)
                 and not tempered(item, self.seen, hero)[1]]
        good = sorted((pair for pair in met if self.seen.clear(pair)
                       and self.seen.effect(pair) <= -STEPS[1][0]), key=beyond_chance)
        names = list(dict.fromkeys([
            *(one for item in known if weight(item) > 1 for one in item.entry.heroes),
            *(pair.other for pair in good)]))
        if names:
            cost = -4 if len(names) > 1 else -2
            text = f"You have answers ready: {listed(map(self.name, names[:3]))}."
        elif known:
            names, cost = list(known[0].entry.heroes), -1
            text = f"You may have an answer ready: {listed(map(self.name, names))}."
        else:
            return None
        if known:
            return reviewed(known[0], text, cost, names)
        return replace(self.seen.reason(
            good[0], f"{text} Against {self.name(names[0])} it"), points=cost, heroes=tuple(names))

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
        """What its team would lose without it.

        Here a hero's overall result counts a little too: the whole team has to face it.
        """
        draft, name, seen = self.table.draft, self.name, self.seen
        team = draft.picks(by.other)
        facing = draft.lineup(by)
        your, their = ("your", "their") if by is MINE else ("the opponent's", "your")
        whose = "your" if by is MINE else "their"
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
                        sum(tempered(item, seen, enemy)[0] for enemy in new), hit,
                        plain=self._strong_against(hit, whose)))
            else:
                reasons.append(reviewed(
                    item, f"Without it {their} combination with {listed(map(name, others))} "
                    "falls apart.", weight(item), others,
                    plain=f"Holds {their} team together"))
        for item in self.library.against.get(hero, ()):
            if set(item.entry.heroes) <= set(facing):
                risks.append(reviewed(
                    item, f"{listed(map(name, item.entry.heroes))} already "
                    f"{'answers' if len(item.entry.heroes) == 1 else 'answer'} it.",
                    -tempered(item, seen, hero)[0] if not risks else 0, item.entry.heroes))
        clear = [(seen.matchup(hero, enemy), f"Against {your} {name(enemy)} it",
                  self._strong_against([enemy], whose) if seen.strong(hero, enemy) is not False
                  else f"Holds against {whose} {name(enemy)}") for enemy in facing]
        clear += [(seen.pair(hero, ally), f"With {name(ally)} the team",
                   f"Works well with {their} {name(ally)}") for ally in team if ally != hero]
        overall = seen.record(hero)
        better, worse = split([
            *(replace(seen.reason(pair, text), plain=plain) for pair, text, plain in clear if pair),
            *([overall] if overall else [])])
        reasons, risks = once(reasons + better, seen), once(risks + worse, seen)
        if by is MINE:
            reasons += self._beats_carriers({one for r in reasons if r.points > 0
                                             for one in r.heroes if one in facing})
        good, bad = self._skills(hero, facing, team)
        reasons, risks = reasons + good, risks + bad
        if under := self.table.under_the_rule(hero):
            (reasons if under.points > 0 else risks).append(under)
        if overall and not overall.effect:
            reasons.append(overall)
        if (stats := seen.hero(hero)) and stats.ban and not stats.rare:
            reasons.append(Reason(
                Basis.OBSERVED, f"Banned after {share(stats.ban)}picks among "
                f"{seen.players.lower()}.", 0,
                brief=f"Banned after {stats.ban.value:.0%} of its picks", sample=stats.ban.sample,
                day=stats.ban.date, source=seen.players))
        touched = {other for r in (*reasons, *risks) for other in r.heroes}
        silent = [enemy for enemy in facing if enemy not in touched]
        unknown = [f"How it does against {listed(map(name, silent))}."] if silent else []
        return Suggestion(
            hero, _sorted(reasons) or (NO_REASON,), tuple(risks) or (NO_WEAKNESS,),
            tuple(unknown), not_reviewed=self._waiting(hero, {*team, *facing} - {hero}),
            headline=_headline(reasons))

    def _skills(self, hero: str, facing: Iterable[str], team: Iterable[str]
                ) -> tuple[list[Reason], list[Reason]]:
        """Why its skills and passives make it worth a ban, or no ban: what it does to those it
        faces and for its own team."""
        seen, both, found = self.seen, self._interplay, []
        field = self._roles.field(facing, team)
        for enemy in facing:
            went = seen.went(seen.matchup(hero, enemy))
            found += [(both.reacts(hero, enemy, field), 1, went, enemy),
                      (both.reacts(enemy, hero, field), -1, went, enemy)]
        for link, loser, by in both.lost(field, hero):
            other = by if loser == hero else loser
            if other in facing:  # what it does to its own team is no reason to keep it
                found.append((link, -1 if loser == hero else 1,
                              seen.went(seen.matchup(hero, other)), other))
        for ally in team:
            if ally != hero and (links := both.beside(hero, ally, team, facing)):
                went = seen.went(seen.pair(hero, ally))
                # Said to whoever bans: what the team loses with it.
                found += [(replace(link, plain=link.broken), 1, went, ally) for link in links]
        return weighed(found)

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


def _headline(reasons: list[Reason]) -> str:
    """The reason that counts most; of equals the one about the player's style."""
    said = [r for r in _sorted(reasons) if r.plain and r.points > 0]
    return max(said, key=lambda r: (r.points, r.basis is Basis.STYLE)).plain if said else (
        NOTHING_CLEAR)


def _sorted(reasons: list[Reason]) -> tuple[Reason, ...]:
    return tuple(sorted(reasons, key=lambda r: (-r.points, list(Basis).index(r.basis))))
