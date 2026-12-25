"""What the app knows about the skills of a hero, in short plain words for the screen."""

from collections.abc import Iterator
from typing import NamedTuple

from draftiqe7.skills.model import ALL, Fact, Reading, What, When, Who

NOT_YET = "The app does not understand this part yet"


class Known(NamedTuple):
    slot: int
    text: str
    quote: str  # the sentence it rests on
    read: bool = True


_WHO = {
    Who.SELF: "itself", Who.ALLY: "an ally", Who.OTHER_ALLY: "an ally but not itself",
    Who.RANDOM_ALLY: "a random ally", Who.FRONT_ALLY: "the foremost ally",
    Who.BACK_ALLY: "the ally in the back row", Who.ALLIES: "all allies",
    Who.OTHER_ALLIES: "all other allies", Who.DEAD_ALLY: "a dead ally",
    Who.DEAD_ALLIES: "all dead allies", Who.ENEMY: "an enemy", Who.RANDOM_ENEMY: "a random enemy",
    Who.FRONT_ENEMY: "the foremost enemy", Who.BACK_ENEMY: "the enemy in the back row",
    Who.ENEMIES: "all enemies", Who.ATTACKER: "the attacker", Who.EVERYBODY: "all heroes",
    Who.OTHERS: "all other heroes"}


def _amount(fact: Fact) -> str:
    unit = "%" if fact.percent else ""
    if fact.amount is None:
        return f"up to {fact.most:g}{unit}" if fact.most is not None else ""
    if fact.most is not None:
        return f"{fact.amount:g}{unit} to {fact.most:g}{unit}"
    return f"{fact.amount:g}{unit}"


def _by(fact: Fact) -> str:
    return f" by {amount}" if (amount := _amount(fact)) else ""


def _many(fact: Fact, one: str) -> str:
    if fact.times == ALL:
        return f"all {one}s"
    return f"{fact.times} {one}{'' if fact.times == 1 else 's'}" if fact.times else f"{one}s"


def _turns(count: float | None) -> str:
    return "" if count is None else f" by {count:g} turn{'' if count == 1 else 's'}"


def _what(fact: Fact, who: str) -> str:
    """The action itself. `who` is already in words."""
    of = "" if fact.who is Who.SELF else f" of {who}"
    to = "" if fact.who is Who.SELF else f" to {who}"
    match fact.what:
        case What.ATTACK:
            return f"Attacks {who}" + (" as an extra attack" if fact.thing == "extra attack"
                                       else "")
        case What.EXTRA_DAMAGE if fact.thing == "reflected":
            return f"Throws {_amount(fact)} of the damage back at the attacker"
        case What.EXTRA_DAMAGE:
            return f"Deals {fact.thing or 'additional damage'}{to}" + (
                f": {_amount(fact)}" if fact.amount and not fact.grows else "")
        case What.GROWS:
            return f"Its {fact.thing} grows with {fact.grows}"
        case What.PENETRATES:
            return f"Gets past {_amount(fact) + ' of ' if _amount(fact) else ''}Defense" + (
                f" of {fact.whom}" if fact.whom else "")
        case What.IGNORES:
            return f"Ignores {fact.thing}"
        case What.HEAL:
            return f"Gives {who} {_amount(fact) + ' ' if fact.amount else ''}Health back"
        case What.BARRIER:
            return f"Grants {who} a barrier"
        case What.BUFF:
            return f"Grants {who} {fact.thing}"
        case What.DEBUFF:
            count = f" ({fact.times} times)" if (fact.times or 0) > 1 else ""
            return f"Inflicts {fact.thing}{count} on {who}"
        case What.STRIP:
            return (f"Dispels {fact.thing}" if fact.thing else f"Dispels {_many(fact, 'buff')}"
                    ) + f" from {who}"
        case What.STEAL:
            return f"Steals {_many(fact, 'buff')} from {who}"
        case What.CLEANSE:
            return (f"Dispels {fact.thing}" if fact.thing else
                    f"Dispels {_many(fact, 'debuff')}") + f" from {who}"
        case What.TRANSFER:
            return f"Passes {_many(fact, 'debuff')} on to {who}"
        case What.PUSH:
            return f"Raises {'its ' if not of else ''}Combat Readiness{of}{_by(fact)}"
        case What.PUSH_BACK:
            return f"Lowers Combat Readiness of {who}{_by(fact)}"
        case What.EXTRA_TURN:
            return "Takes an Extra Turn" if fact.who is Who.SELF else f"Gives {who} an Extra Turn"
        case What.REVIVE:
            return "Comes back to life" if fact.who is Who.SELF else f"Revives {who}"
        case What.COOLDOWN_DOWN:
            return f"Shortens {'its cooldowns' if not of else 'the cooldowns' + of}" + (
                _turns(fact.amount) if fact.times != ALL else " fully")
        case What.COOLDOWN_UP:
            return f"Lengthens {'its cooldowns' if not of else 'the cooldowns' + of}" + (
                _turns(fact.amount) if fact.times != ALL else " fully")
        case What.COOLDOWN_RESET:
            thing = fact.thing if fact.thing and fact.thing != "this skill" else ""
            return f"Resets the cooldown of {thing}" if thing else (
                "Resets its cooldown" if fact.who is Who.SELF else f"Resets the cooldowns{of}")
        case What.BUFFS_LONGER | What.DEBUFFS_SHORTER | What.BUFFS_SHORTER | What.DEBUFFS_LONGER:
            kind = fact.what.value.removeprefix("makes ").split()[0]
            longer = "longer" in fact.what.value
            return f"Makes {kind} of {who} {'longer' if longer else 'shorter'}" + _turns(
                fact.amount)
        case What.DETONATE:
            return f"Detonates {fact.thing} on {who}"
        case What.INJURY:
            return f"Inflicts injuries on {who}" + (
                f", {_amount(fact)}" if _amount(fact) else "")
        case What.HEALTH_COST:
            if fact.who is not Who.SELF:
                return f"Costs {fact.whom or who} {_amount(fact)} of its Health"
            return f"Pays with {_amount(fact)} of its Health"
        case What.STAT_UP | What.STAT_DOWN:
            verb = "Raises" if fact.what is What.STAT_UP else "Lowers"
            return f"{verb} {fact.thing}{of}{_by(fact)}"
        case What.ACTIVATE:
            return f"Sets off {fact.thing}"
        case What.REPLACE:
            return f"Uses {fact.thing} instead"
        case What.EXTRA_ATTACK:
            return "Attacks once more" if fact.who is Who.SELF else f"Makes {who} attack as well"
        case What.COUNTERATTACK:
            name = f" with {fact.thing}" if fact.thing else ""
            return f"Counterattacks{name}" if fact.who is Who.SELF else (
                f"Makes {who} counterattack")
        case What.DUAL_ATTACK:
            return "Sets off a Dual Attack" + ("" if fact.who is Who.SELF else f" from {who}")
        case What.LESS_DAMAGE | What.MORE_DAMAGE:
            less = "less" if fact.what is What.LESS_DAMAGE else "more"
            name = who[:1].upper() + who[1:] if fact.who is not Who.SELF else ""
            some = f" from {fact.thing}" if fact.thing else ""
            suffers = "suffer" if fact.who in (Who.ALLIES, Who.OTHER_ALLIES, Who.ENEMIES) else (
                "suffers" if name else "Suffers")
            return f"{name} {suffers} {_amount(fact)} {less} damage{some}".strip()
        case What.DAMAGE_CAP:
            return f"One attack takes at most {_amount(fact)} of its Health"
        case What.DAMAGE_SHARE:
            return f"Takes {_amount(fact)} of the damage of {who} on itself"
        case What.IMMUNE:
            return f"Is immune to {fact.thing}"
        case What.FORBIDS:
            name = "" if fact.who is Who.SELF else who[:1].upper() + who[1:] + " "
            return f"{name}cannot {fact.thing}" if name else f"Cannot {fact.thing}"
        case What.GAIN:
            return "Gains " + ({ALL: "all ", 2: "double "}.get(fact.times, "")) + (
                f"{fact.amount:g} " if fact.amount else "") + fact.thing
        case What.SPEND:
            return "Uses up " + ("all its " if fact.times == ALL else "") + (
                f"{fact.amount:g} " if fact.amount else "") + fact.thing
        case What.TAKE:
            return f"Takes {_amount(fact)} {fact.thing} from {who}"
        case What.CHANCE_UP:
            return f"Raises the chance of its effects{_by(fact)}"
        case What.NOTE | What.CHANGE:
            return fact.thing[:1].upper() + fact.thing[1:]
    return fact.what.value


def words(fact: Fact) -> str:
    """One fact in one short line."""
    who = fact.whom or _WHO.get(fact.who, fact.who.value)
    parts = [_what(fact, who)]
    if fact.turns:
        parts.append(f"for {fact.turns} turn{'' if fact.turns == 1 else 's'}")
    text = " ".join(parts)
    if fact.grows and fact.what is not What.GROWS and fact.thing != "reflected":
        text += f", growing with {fact.grows}"
    if fact.chance is not None and fact.chance < 100:
        text += f" ({fact.chance}% chance)" if fact.chance else " (by chance)"
    when = "" if fact.when in (When.USE, When.ALWAYS, When.OTHER) else fact.when.value
    # The words of the condition say it better than the kind of trigger where both exist.
    if fact.if_ and (when or fact.when is When.OTHER) and fact.if_.startswith(
            ("when ", "after ", "at ", "every ", "each ", "upon ")) and (
            fact.when is When.OTHER or fact.if_.count(",") == 0 and _names_it(fact)):
        when = ""
    said = ", ".join(filter(None, (when, fact.if_)))
    if said:
        text += f", {said}"
    if fact.limit:
        text += f", {fact.limit}"
    return text


def _names_it(fact: Fact) -> bool:
    """Whether the words of the condition are the trigger itself, not a further state."""
    return any(word in fact.if_ for word in (
        "attack", "dies", "critical", "uses", "turn", "lethal", "evades", "defeat", "suffer"))


def knows(reading: Reading) -> Iterator[Known]:
    """Everything about the skills in their order, and what is not understood."""
    slots = sorted({*(fact.slot for fact in reading.facts),
                    *(unread.slot for unread in reading.unread)})
    for slot in slots:
        said = set()
        for fact in reading.facts:
            if fact.slot == slot and (text := words(fact)) not in said:
                said.add(text)
                yield Known(slot, text, fact.quote)
        for unread in reading.unread:
            if unread.slot == slot:
                yield Known(slot, f"{NOT_YET}: {unread.quote}", unread.quote, False)
