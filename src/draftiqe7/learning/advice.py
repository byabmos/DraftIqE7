"""Explained suggestions from a model, and a check on how past ones turned out."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date
from statistics import NormalDist

from draftiqe7.learning.model import MIN_MATCHES, Evidence, Model, pair_key


@dataclass(frozen=True)
class Reason:
    text: str
    lift: float
    confidence: str


@dataclass(frozen=True)
class Suggestion:
    hero_id: str
    score: float
    reasons: tuple[Reason, ...]


def _reason(text: str, evidence: Evidence, lift: float, today: date) -> Reason:
    return Reason(
        f"{text}: {lift * 100:+.1f} points against expectation, from {evidence.matches} "
        f"matches, latest {evidence.latest:%Y-%m-%d}",
        lift, evidence.confidence(today),
    )


def suggest(
    model: Model,
    eligible: Collection[str],
    allies: Collection[str],
    enemies: Collection[str],
    today: date,
    limit: int = 5,
) -> list[Suggestion]:
    """Eligible heroes with positive evidence, best first. Empty when there is none.

    `eligible` comes from roster.eligible_hero_ids, the only eligibility rule.
    """
    found = []
    for hero in sorted(set(eligible) - set(allies)):
        reasons = []
        if model.strength(hero):
            evidence = model.heroes[hero]
            reasons.append(_reason("Results overall", evidence, evidence.lift, today))
        for ally in sorted(allies):
            if lift := model.synergy(hero, ally):
                reasons.append(_reason(
                    f"With {ally}", model.pairs[pair_key(hero, ally)], lift, today))
        for enemy in sorted(enemies):
            if lift := model.counter(hero, enemy):
                reasons.append(_reason(
                    f"Against {enemy}", model.matchups[pair_key(hero, enemy)], lift, today))
        current = [reason for reason in reasons if reason.confidence != "outdated"]
        score = sum(reason.lift for reason in current)
        if score > 0:
            found.append(Suggestion(hero, score, tuple(reasons)))
    return sorted(found, key=lambda item: (-item.score, item.hero_id))[:limit]


@dataclass(frozen=True)
class Outcome:
    """One finished match in which suggestions had been shown."""

    model_version: int
    followed: bool
    won: bool


@dataclass(frozen=True)
class Review:
    followed: int
    ignored: int
    difference: float | None  # win rate when followed minus when ignored
    verdict: str


def review(outcomes: Iterable[Outcome], model_version: int) -> Review:
    """Did following a model's suggestions go with winning more often?

    Reported to the user only. It never adjusts scores by itself.
    """
    groups: dict[bool, list[bool]] = {True: [], False: []}
    for outcome in outcomes:
        if outcome.model_version == model_version:
            groups[outcome.followed].append(outcome.won)
    yes, no = groups[True], groups[False]
    if min(len(yes), len(no)) < MIN_MATCHES:
        return Review(len(yes), len(no), None, "not enough matches")
    # One extra win and loss per group avoids certainty from lopsided results.
    a, b = ((sum(group) + 1) / (len(group) + 2) for group in (yes, no))
    spread = (a * (1 - a) / len(yes) + b * (1 - b) / len(no)) ** 0.5
    if abs(a - b) <= NormalDist().inv_cdf(0.975) * spread:
        verdict = "no clear difference"
    else:
        verdict = "helped" if a > b else "did not help"
    return Review(len(yes), len(no), a - b, verdict)
