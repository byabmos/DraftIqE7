"""A draft as somebody has to see it who looks for a mistake in the advice.

Every step in order, and for each own step what the app had suggested: its first list and the
thought-out one, with reasons and risks, then the plan. What stood on the screen is kept for
the last drafts (shown.py). For the others the same questions are asked again, with the data
and heroes of today, and the text says so, since the answers may be others then.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from functools import cached_property

from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Advice, Plan, Point, Reason, Situation, Suggestion
from draftiqe7.draft.report import describe
from draftiqe7.draft.state import Action, Draft, Kind, Side
from draftiqe7.roster import Readiness, RosterEntry

_STEPS = {Kind.PRE_BAN: "pre-ban", Kind.PICK: "pick", Kind.FINAL_BAN: "ban"}
_LEVELS = {Readiness.READY: "Ready", Readiness.BUILT: "Built",
           Readiness.IN_PROGRESS: "In progress", Readiness.PLANNED: "Planned"}

Name = Callable[[str], str]
Key = tuple  # one state of a draft; see `key`


def key(draft: Draft) -> Key:
    return draft.first, draft.mock.number if draft.mock else 0, draft.actions


@dataclass(frozen=True)
class Look:
    """What the app said about one state of a draft."""

    first: Advice  # the list that stood there at once
    name: Name
    thought: Advice | None = None  # the one that took its place

    @cached_property
    def text(self) -> str:
        """In words. Not quick, so it is never asked for on the screen's thread."""
        first, name = self.first, self.name
        if first.target is None:
            return "\n".join(_fight(first, name))
        said = _list("First list", first, name)
        if self.thought is not None:
            said += _list("Thought-out list", self.thought, name)
        elif first.target.kind is not Kind.PRE_BAN and first.suggestions:
            said.append(" No thought-out list stood there.")
        return "\n".join(said + _team_plan((self.thought or first).plan, name))


def _reason(reason: Reason) -> str:
    said = [f"{reason.points:+}" if reason.points else " 0", reason.text]
    if reason.sample:
        said.append(f"[{reason.sample} matches]")
    if reason.day:
        said.append(f"[{reason.day}]")
    if reason.why:
        said.append(f"({reason.why})")
    return " ".join(said)


def _suggestion(number: int, one: Suggestion, name: Name) -> list[str]:
    lines = [f"  {number}. {name(one.hero)}, {one.total} points, {one.confidence.value} "
             "confidence" + (", only by its results overall" if one.general else "")]
    if one.headline:
        lines.append(f"     In short: {one.headline}")
    if one.outlook is not None:
        ahead = one.outlook
        lines.append("     Thought through: " + ", ".join(filter(None, (
            f"worth {ahead.worth:.1f}",
            f"answered by {name(ahead.answer)} ({ahead.cost:.1f})" if ahead.answer else "",
            f"they ban {name(ahead.lost)}" if ahead.lost else "",
            f"left: {_names(ahead.four, name)}" if ahead.four else "",
            f"together with {_names(ahead.beside, name)}" if ahead.beside else ""))))
    for title, reasons in (("For", one.reasons), ("Against", one.risks)):
        lines += [f"     {title}: {_reason(reason)}" for reason in reasons]
    lines += [f"     Unknown: {text}" for text in one.unknown]
    return lines


def _names(heroes: Iterable[str], name: Name) -> str:
    return ", ".join(map(name, heroes))


def _list(title: str, advice: Advice, name: Name) -> list[str]:
    lines = [f" {title}{' (a close call)' if advice.close else ''}:"]
    if advice.nothing is not None:
        lines.append(f"  Nothing suggested: {advice.nothing.text}")
    if advice.caution is not None:
        lines.append(f"  Caution: {advice.caution.text}")
    for number, one in enumerate(advice.suggestions, 1):
        lines += _suggestion(number, one, name)
    return lines


def _team_plan(plan: Plan | None, name: Name) -> list[str]:
    if plan is None:
        return []
    said = [f"needs {', '.join(plan.needs)}" if plan.needs else "",
            f"third pick {name(plan.third)}: {plan.third_why}" if plan.third else "",
            f"cannot be banned: {_names(plan.fixed, name)}" if plan.fixed else "",
            f"playstyle {', '.join(plan.styles)}" if plan.styles else ""]
    return [f" Plan for the team: {'; '.join(filter(None, said))}"] if any(said) else []


def _fight(advice: Advice, name: Name) -> list[str]:
    plan = advice.fight
    if plan is None:
        return ["The plan for the fight comes after both bans."]

    def point(title: str, one: Point | None) -> list[str]:
        if one is None:
            return []
        said = one.text and one.text + ("" if one.sure else " (a guess or a habit)")
        who = name(one.hero) if one.hero else ""
        return [f" {title}: {': '.join(filter(None, (who, said)))}"
                + (f" [{one.why}]" if one.why else "")]

    lines = ["Plan for the fight"]
    for spot, one in plan.places:
        lines += point(f"Place, {spot.value}", one)
    lines += point("Their danger", plan.danger) + point("First target", plan.first)
    for title, points in (("Leave alone at first", plan.leave), ("Careful", plan.careful)):
        for one in points:
            lines += point(title, one)
    if plan.start:
        lines.append(f" Start: {plan.start}" + (f" [{plan.start_why}]" if plan.start_why else ""))
    return lines


def story(draft: Draft, name: Name, shown: Mapping[Key, str], coach: Coach | None,
          today: Situation | None, remark: str = "",
          cancelled: Callable[[], bool] = lambda: False) -> str:
    """All of it as text. `shown`: what stood on the screen, by the state of the draft. It
    thinks for some seconds on a slow PC, so it runs beside the screen; `coach.ahead.Cancelled`
    is raised when nobody waits any more. Without a coach nothing is worked out again."""

    def look(before: Draft) -> list[str]:
        if (kept := shown.get(key(before))) is not None:
            return [" As it stood on the screen.", kept]
        if coach is None:
            return [" What stood on the screen was not kept."]
        situation = replace(today, draft=before, target=None)
        advice = coach.advise(situation)
        thought = coach.think(situation, advice, cancelled)
        return [" Worked out again for this report, with today's data and heroes. It may have "
                "been different in the match.",
                Look(advice, name, thought if thought is not advice else None).text]

    said = [remark, describe(draft, name).rstrip(), "", "What the app suggested at each own step"]
    if today is not None:
        styles = ", ".join(sorted(style.value for style in today.playstyles)) or "none chosen"
        said.append(f"Playstyle now: {styles}. Statistics now: {today.group or 'none'}. Built "
                    f"heroes are suggested: {'yes' if today.include_built else 'no'}.")
    for place, action in enumerate(draft.actions):
        if action.side is Side.MINE:
            said += ["", _step(place, action, name),
                     *look(replace(draft, actions=draft.actions[:place], undone=()))]
    if draft.finished:
        said += ["", "After the last ban", *look(replace(draft, undone=()))]
    return "\n".join(said).strip() + "\n"


def _step(place: int, action: Action, name: Name) -> str:
    return f"Step {place + 1}, my {_STEPS[action.kind]}: {name(action.hero)}"


def own_heroes(roster: Mapping[str, RosterEntry], name: Name) -> str:
    """How far each own hero is geared, and its speed."""
    if not roster:
        return "No heroes entered.\n"
    lines = [f"{len(roster)} own heroes, with how far they are geared and their speed"]
    for level, title in _LEVELS.items():
        those = sorted((entry for entry in roster.values() if entry.readiness is level),
                       key=lambda entry: name(entry.hero_id))
        if those:
            lines += ["", f"{title}: {len(those)}"]
            lines += [f"  {name(entry.hero_id)}, "
                      + (f"Speed {entry.speed}" if entry.speed else "Speed not known")
                      + (", unavailable" if entry.unavailable else "") for entry in those]
    return "\n".join(lines) + "\n"
