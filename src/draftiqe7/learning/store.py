"""Saved model versions: when a new one is accepted, and how to go back."""

import hashlib
import json
import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from draftiqe7.learning.model import METHOD_VERSION, Evidence, Model, build, error
from draftiqe7.learning.records import Match, Mode, permitted_sources, usable

MIN_TOTAL = 500  # matches before any model is made
MIN_NEW = 100  # further matches before the next one is tried
CHECK_SHARE = 0.2  # the newest matches, kept back to test each candidate


class StoreError(ValueError):
    pass


@dataclass(frozen=True)
class Saved:
    version: int
    model: Model
    data_id: str  # identifies exactly which matches were used
    sources: tuple[str, ...]


@dataclass(frozen=True)
class Attempt:
    accepted: bool
    reason: str
    version: int | None = None


def data_id(matches: list[Match]) -> str:
    """The same matches always give the same ID."""
    lines = sorted(
        repr((m.source, m.id, m.played.isoformat(), m.mode.value, sorted(m.first),
              sorted(m.second), m.first_won))
        for m in matches
    )
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


class ModelStore:
    """One folder per battle format, holding numbered versions and a pointer.

    Permission is applied here, both when learning and when reading, so a caller
    cannot forget it. By default nothing is permitted.
    """

    def __init__(
        self,
        directory: Path,
        mode: Mode,
        *,
        approved_sources: frozenset[str] = frozenset(),
        use_personal: bool = False,
    ) -> None:
        self._approved = approved_sources
        self._use_personal = use_personal
        self._folder = directory / "models" / mode.value
        self._mode = mode

    def versions(self) -> list[int]:
        return sorted(
            int(path.stem.removeprefix("model-"))
            for path in self._folder.glob("model-*.json")
            if path.stem.removeprefix("model-").isdigit()
        )

    def active(self) -> Saved | None:
        """The version in use, or the newest older one that can be read and used.

        A version built from a source no longer permitted, or from personal
        matches after consent is withdrawn, is passed over.
        """
        try:
            chosen = int((self._folder / "active").read_text(encoding="ascii"))
        except (OSError, ValueError):
            return None
        for version in reversed([v for v in self.versions() if v <= chosen]):
            try:
                saved = self.load(version)
            except StoreError:
                continue
            if self._permitted(saved):
                return saved
        return None

    def _permitted(self, saved: Saved) -> bool:
        return permitted_sources(self._approved, self._use_personal).issuperset(saved.sources)

    def _already_learned(self, wanted: str) -> bool:
        for version in self.versions():
            try:
                if self.load(version).data_id == wanted:
                    return True
            except StoreError:
                continue
        return False

    def load(self, version: int) -> Saved:
        try:
            saved = json.loads(self._path(version).read_text(encoding="utf-8"))
            body = saved["body"]
            if saved["sha256"] != _digest(body):
                raise StoreError(f"Model {version} was altered or damaged")
            if body["method"] != METHOD_VERSION or body["mode"] != self._mode.value:
                raise StoreError(f"Model {version} does not suit this version of the app")
            return Saved(version, _decode(body), body["data_id"], tuple(body["sources"]))
        except (OSError, ValueError, KeyError, TypeError) as failure:
            if isinstance(failure, StoreError):
                raise
            raise StoreError(f"Model {version} could not be read") from failure

    def use(self, version: int) -> None:
        """Switch to a saved version, for example to undo an update."""
        if not self._permitted(self.load(version)):
            raise StoreError(f"Model {version} uses matches that are not permitted")
        self._write(self._folder / "active", str(version))

    def learn(
        self,
        matches: Iterable[Match],
        today: date,
        builder: Callable[[list[Match], Mode, date], Model] = build,
    ) -> Attempt:
        """Try to make a better version from those matches that may be used.

        A candidate is accepted only if it predicts recent matches it has not seen
        better than guessing, and at least as well as the version in use.
        """
        matches = usable(matches, self._mode, today, approved_sources=self._approved,
                         use_personal=self._use_personal)
        current = self.active()
        if len(matches) < MIN_TOTAL:
            return Attempt(False, f"{len(matches)} of {MIN_TOTAL} matches needed")
        # Work in whole blocks, so that no single result can decide whether, or
        # when, a new version appears.
        whole = MIN_TOTAL + (len(matches) - MIN_TOTAL) // MIN_NEW * MIN_NEW
        matches = matches[:whole]  # oldest first
        if current and len(matches) - current.model.matches < MIN_NEW:
            return Attempt(False, f"Waiting for {MIN_NEW} new matches")
        used = data_id(matches)
        if self._already_learned(used):  # so that undoing a version stays undone
            return Attempt(False, "A saved version already uses these matches")
        cut = round(len(matches) * (1 - CHECK_SHARE))
        earlier, recent = matches[:cut], matches[cut:]
        candidate = error(builder(earlier, self._mode, today), recent)
        if candidate >= error(None, recent):
            return Attempt(False, "No better than guessing on recent matches")
        # The version in use has seen some of these matches, which favours it.
        if current and candidate > error(current.model, recent):
            return Attempt(False, "Not better than the version in use")
        version = max(self.versions(), default=0) + 1
        body = _encode(builder(matches, self._mode, today))
        body |= {
            "method": METHOD_VERSION, "data_id": used,
            "sources": sorted({match.source for match in matches}),
        }
        self._write(self._path(version), json.dumps({"sha256": _digest(body), "body": body}))
        self.use(version)
        return Attempt(True, "Predicts recent matches better", version)

    def _path(self, version: int) -> Path:
        return self._folder / f"model-{version:04d}.json"

    def _write(self, path: Path, text: str) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)


def _digest(body: dict) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def _pack(evidence: Evidence) -> list:
    return [evidence.matches, evidence.weight, evidence.expected, evidence.rate,
            evidence.margin, evidence.latest.isoformat()]


def _unpack(row: list) -> Evidence:
    matches, weight, expected, rate, margin, latest = row
    return Evidence(matches, weight, expected, rate, margin, date.fromisoformat(latest))


def _encode(model: Model) -> dict:
    return {
        "mode": model.mode.value, "built": model.built.isoformat(), "matches": model.matches,
        "first_rate": model.first_rate,
        "heroes": [[hero, _pack(e)] for hero, e in model.heroes.items()],
        "pairs": [[a, b, _pack(e)] for (a, b), e in model.pairs.items()],
        "matchups": [[a, b, _pack(e)] for (a, b), e in model.matchups.items()],
    }


def _decode(body: dict) -> Model:
    return Model(
        mode=Mode(body["mode"]), built=date.fromisoformat(body["built"]),
        matches=body["matches"], first_rate=body["first_rate"],
        heroes={hero: _unpack(row) for hero, row in body["heroes"]},
        pairs={(a, b): _unpack(row) for a, b, row in body["pairs"]},
        matchups={(a, b): _unpack(row) for a, b, row in body["matchups"]},
    )
