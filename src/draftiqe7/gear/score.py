"""How good a build is for one hero, as one number, and quickly.

The number is a sum of logarithms: each aim counts by its share, and what counts is by how much
it grows, not how large it is. So 0.03 more means about 3% better on the whole, whatever the
hero. It compares builds of the same hero. It says nothing about winning.
"""

from collections.abc import Iterable, Mapping, Sequence
from math import exp, inf, log
from operator import add

from draftiqe7.account.model import GearPiece
from draftiqe7.calc.formulas import DEFENSE_DIVISOR, MOST_CRITICAL_DAMAGE
from draftiqe7.gear.heroes import GearHero
from draftiqe7.gear.needs import Aim, Critical, Needs, Way
from draftiqe7.gear.sets import SETS, complete
from draftiqe7.gear.stats import ALMOST, VALUES, Value, piece_adds, set_adds
from draftiqe7.gear.wishes import Rules, Wish

ATTACK, HEALTH, DEFENSE, SPEED, CHANCE, CRITICAL, EFFECT, RESIST = range(8)
SETS_AT = 8  # where the sets of a sum stand: three bits for each set
CODES = {name: 1 << 3 * place for place, name in enumerate(SETS)}
# So that one good roll counts about the same for each aim (docs/gear.md).
SPEED_COUNTS, EFFECT_COUNTS = 2.0, 0.5
MISSED, FAR = 1.0, 10.0  # a missed wish or limit weighs more than any gain, the more the further
SAME = 1e-9
Row = tuple[float, ...]  # eight stats and the code of the sets


def worn_of(code: int, name: str) -> int:
    """How many pieces of a set a sum holds."""
    return code // CODES[name] & 7


class Scorer:
    """Judges builds of one hero, given as rows that are added up."""

    def __init__(self, hero: GearHero, needs: Needs, way: Way, wish: Wish, rules: Rules) -> None:
        self.hero, self.way, self.wish = hero, way, wish
        self.base = hero.base.values
        self.start: Row = (*hero.base.start(), 0)
        self.own_chance = needs.chance_of_its_own
        self.critical = needs.critical if way.critical else Critical.NEVER
        self._weigh(needs, way)
        self.required = self._required_sets(hero, wish)
        self.low = tuple((VALUES.index(value), number, max(1.0, number))
                         for value, number in wish.lowest.items())
        self.high = tuple((VALUES.index(value), number, max(1.0, number))
                          for value, number in wish.highest.items())
        self._bonuses: dict[int, tuple[float, ...]] = {}
        self.now = self.add(self.row(piece) for piece in hero.worn)
        self.now_aims = self.aims(self.now)
        self.floors: dict[Aim, float] = {}
        self.least_chance = 0.0
        # A hero whose wishes are not met yet may give something up for them.
        if not wish.may_get_worse and not self.missed(self.now):
            for aim, amount in self.now_aims.items():
                most = rules.speed_loss if aim is Aim.SPEED else rules.other_loss
                self.floors[aim] = amount + (log(1 - most) if most < 1 else -inf) - SAME
        # The average alone would let sure critical hits go for more Critical Hit Damage.
        if self.floors and self.hits and self.critical is Critical.COUNTS:
            self.least_chance = (min(self.stats(self.now)[CHANCE], 100 - self.own_chance)
                                 - 100 * rules.other_loss)
        self.strict = bool(self.low or self.high or self.required or self.floors)
        self.now_value = self.value(self.now)

    def _weigh(self, needs: Needs, way: Way) -> None:
        shares = way.shares
        self.hits = shares.get(Aim.DAMAGE, 0.0) if needs.damage else 0.0
        help_ = shares.get(Aim.HELP, 0.0) if needs.help else 0.0
        body = [0.0] * 3
        for place, value in enumerate(VALUES[:3]):
            body[place] = (self.hits * needs.damage.get(value, 0.0)
                           + help_ * needs.help.get(value, 0.0))
        self.damage_from, self.help_from = (
            tuple((VALUES.index(value), share) for value, share in grown.items())
            for grown in (needs.damage, needs.help))
        self.counted = tuple(aim for aim in (
            Aim.SPEED, Aim.RESISTANCE, Aim.EFFECTIVENESS, Aim.SURVIVAL, Aim.DAMAGE, Aim.HELP)
            if aim is Aim.SPEED or (shares.get(aim, 0) and (aim is not Aim.DAMAGE or needs.damage)
                                    and (aim is not Aim.HELP or needs.help)))
        survival = shares.get(Aim.SURVIVAL, 0.0)
        body[HEALTH] += survival
        self.weights = (*body, survival, SPEED_COUNTS * (
            shares.get(Aim.SPEED, 0.0) + help_ * needs.help.get(Value.SPEED, 0.0)), self.hits,
            EFFECT_COUNTS * shares.get(Aim.EFFECTIVENESS, 0.0),
            EFFECT_COUNTS * shares.get(Aim.RESISTANCE, 0.0))

    def _required_sets(self, hero: GearHero, wish: Wish) -> tuple[str, ...]:
        """The sets a build must have: those wished, or those of now that do more than stats."""
        if wish.sets is not None:
            return tuple(name for name in wish.sets if name in SETS)
        if self.way.sets:
            return self.way.sets
        return tuple(bonus.name for bonus, times in complete(
            piece.gear_set for piece in hero.worn) if bonus.besides
            for _ in range(times))

    # Sums

    def row(self, piece: GearPiece) -> Row:
        return (*piece_adds(piece, self.base), CODES.get(piece.gear_set, 0))

    def add(self, rows: Iterable[Row]) -> Row:
        return tuple(map(sum, zip(self.start, *rows, strict=True)))

    def bonus(self, code: int) -> tuple[float, ...]:
        """What the sets of this code add: eight stats, more damage as a logarithm, and how far
        the sets are from those required."""
        found = self._bonuses.get(code)
        if found is None:
            worn = [name for name in SETS for _ in range(worn_of(code, name))]
            adds, damage = set_adds(worn, self.base)
            missing = 0.0
            for name in dict.fromkeys(self.required):  # in one order, on every run
                need = SETS[name].pieces * self.required.count(name)
                missing += max(0, need - worn_of(code, name)) / need
            found = self._bonuses[code] = (*adds, self.hits * log(1 + damage), missing)
        return found

    def stats(self, total: Row) -> tuple[float, ...]:
        """The final stats of a sum, with its sets."""
        return tuple(map(add, total[:SETS_AT], self.bonus(total[SETS_AT])))

    # Judging

    def value(self, total: Row) -> float:
        """How good a build is. Only differences between builds of this hero mean something."""
        return self.best_of(total, ((0.0,) * 8 + (0,),), (0,))[0]

    def loosely(self, total: Row) -> float:
        """The value with a small price for what is missed, so that a search can pass through
        builds that are not allowed on its way to better ones."""
        strict, self.strict = self.strict, False
        value = self.value(total)
        self.strict = strict
        return value - self.missed(total, 0.0, 2.0) if strict else value

    def _strike(self, chance: float, extra: float) -> float:
        """What a hit does on average beside a plain one, by the formula of calc/formulas.py."""
        if self.critical is Critical.NEVER:
            return 1.0
        extra = min(extra / 100, MOST_CRITICAL_DAMAGE)
        if self.critical is Critical.ALWAYS:
            return extra
        return 1 + min(chance + self.own_chance, 100.0) / 100 * (extra - 1)

    def best_of(self, others: Row, rows: Sequence[Row], choices: Iterable[int],
                above: float = -inf) -> tuple[float, int]:
        """The best row to add to a sum, by its place, and the value then. -1: none is above
        `above`. This is where the time goes."""
        a0, h0, d0, s0, c0, k0, e0, r0, code0 = others
        w_a, w_h, w_d, w_body, w_s, w_hit, w_e, w_r = self.weights
        bonuses, bonus, strike, strict = self._bonuses, self.bonus, self._strike, self.strict
        best, chosen = above, -1
        for place in choices:
            a, h, d, s, c, k, e, r, code = rows[place]
            code += code0
            b = bonuses.get(code) or bonus(code)
            defense = d0 + d + b[2]
            value = (w_h * log(h0 + h + b[1]) + w_body * log(1 + defense / DEFENSE_DIVISOR)
                     + w_s * log(s0 + s + b[3]) + b[8])
            if w_a:
                value += w_a * log(a0 + a + b[0])
            if w_d:
                value += w_d * log(defense)
            if w_hit:
                value += w_hit * log(strike(c0 + c + b[4], k0 + k + b[5]))
            if w_e:
                value += w_e * log(1 + (e0 + e + b[6]) / 100)
            if w_r:
                value += w_r * log(1 + (r0 + r + b[7]) / 100)
            if value <= best + SAME:
                continue  # a missed wish can only lower it further
            if strict:
                value -= self.missed((a0 + a, h0 + h, d0 + d, s0 + s, c0 + c, k0 + k, e0 + e,
                                      r0 + r, code), enough=value - best)
                if value <= best + SAME:
                    continue
            best, chosen = value, place
        return best, chosen

    def missed(self, total: Row, once: float = MISSED, far: float = FAR,
               enough: float = inf) -> float:
        """How far a build is from the wishes, and from what nobody may take away. 0: all met.
        Each one missed costs `once`, and `far` more the further it is. Stops counting from
        `enough` on."""
        stats, found = self.stats(total), 0.0
        if sets := self.bonus(total[SETS_AT])[9]:
            found += once + far * sets
        for place, number, size in self.low:
            if (short := number - stats[place]) > ALMOST:
                found += once + far * short / size
        for place, number, size in self.high:
            # The game shows whole numbers, so 150.7 is still 150.
            if (over := stats[place] - number - 1) >= -ALMOST:
                found += once + far * (over + 1) / size
        if (short := self.least_chance - stats[CHANCE]) > ALMOST:
            found += once + far * short / 100
        for aim, floor in self.floors.items():
            if found >= enough:
                break
            if (short := floor - self.aim(aim, stats, total)) > 0:
                found += once + far * short
        return found

    def aim(self, aim: Aim, stats: tuple[float, ...], total: Row) -> float:
        """One aim by itself, as a logarithm."""
        if aim is Aim.SPEED:
            return log(stats[SPEED])
        if aim is Aim.SURVIVAL:
            return log(stats[HEALTH] * (1 + stats[DEFENSE] / DEFENSE_DIVISOR))
        if aim is Aim.EFFECTIVENESS:
            return log(1 + stats[EFFECT] / 100)
        if aim is Aim.RESISTANCE:
            return log(1 + stats[RESIST] / 100)
        if aim is Aim.HELP:
            return sum(share * log(stats[place]) for place, share in self.help_from)
        found = log(self._strike(stats[CHANCE], stats[CRITICAL])
                    ) + self.bonus(total[SETS_AT])[8] / self.hits
        for place, share in self.damage_from:
            found += share * log(stats[place])
        return found

    def aims(self, total: Row) -> dict[Aim, float]:
        """Each aim that counts, the quickest to work out first."""
        stats = self.stats(total)
        return {aim: self.aim(aim, stats, total) for aim in self.counted}

    def changes(self, total: Row) -> dict[Aim, float]:
        """By how much each aim changes against now, as a share: 0.05 is 5% more."""
        return {aim: exp(value - self.now_aims[aim]) - 1
                for aim, value in self.aims(total).items()}

    def gain(self, total: Row) -> float:
        """How much better a build is than the one of now, over all aims, as a share."""
        return exp(self.value(total) + self.missed(total)
                   - self.now_value - self.missed(self.now)) - 1

    def allowed(self, value: float) -> bool:
        """Whether the hero is not worse off than now, or the player has allowed it. What may not
        be taken away weighs so much in the value that no gain makes up for it."""
        return self.wish.may_get_worse or value >= self.now_value - SAME

    # For the search: what one point more is worth at some build

    def slope(self, total: Row) -> tuple[float, ...]:
        stats = self.stats(total)
        w_a, w_h, w_d, w_body, w_s, w_hit, w_e, w_r = self.weights
        a, h, d, s, c, k, e, r = stats
        strike = self._strike(c, k)
        extra = min(k / 100, MOST_CRITICAL_DAMAGE)
        chance = {Critical.COUNTS: min(c + self.own_chance, 100) / 100, Critical.ALWAYS: 1.0,
                  Critical.NEVER: 0.0}[self.critical]
        found = [w_a / a, w_h / h, w_d / max(d, 1) + w_body / (DEFENSE_DIVISOR + d), w_s / s,
                 w_hit * (extra - 1) / 100 / strike if self.critical is Critical.COUNTS
                 and c + self.own_chance < 100 else 0.0,
                 w_hit * chance / 100 / strike if k < 100 * MOST_CRITICAL_DAMAGE else 0.0,
                 w_e / (100 + e), w_r / (100 + r)]
        return tuple(found)

    def pull(self, total: Row) -> tuple[tuple[float, ...], ...]:
        """For every missed wish and limit: which stats would mend it, as further prices."""
        stats, found = self.stats(total), []
        for place, number, size in self.low:
            if number - stats[place] > ALMOST:
                found.append(tuple(1 / size if at == place else 0.0 for at in range(8)))
        for place, number, size in self.high:
            if stats[place] - number - 1 >= -ALMOST:
                found.append(tuple(-1 / size if at == place else 0.0 for at in range(8)))
        if self.least_chance - stats[CHANCE] > ALMOST:
            found.append(tuple(0.01 if at == CHANCE else 0.0 for at in range(8)))
        aims = self.aims(total) if self.floors else {}
        for aim, floor in self.floors.items():
            if aims[aim] < floor:
                found.append(tuple(self.aims((*total[:at], total[at] + 1, *total[at + 1:]))[aim]
                                   - aims[aim] for at in range(8)))
        return tuple(found)


def scorers(heroes: Iterable[GearHero], needs: Mapping[int, Needs], wishes: Mapping[int, Wish],
            rules: Rules) -> dict[int, Scorer]:
    """One for each hero, by key. A hero without a way to build it cannot be judged."""
    found = {}
    for hero in heroes:
        wish = wishes.get(hero.key, Wish())
        if way := needs[hero.key].way(wish.way):
            found[hero.key] = Scorer(hero, needs[hero.key], way, wish, rules)
    return found
