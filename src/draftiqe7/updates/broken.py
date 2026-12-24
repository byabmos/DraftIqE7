"""Updates that are broken on purpose, to see that the app refuses them.

They are made from the data in use and go through the very check that every real update
has to pass. Nothing is laid ready, so nothing could come into use even if one passed.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from draftiqe7.models.hero import INSTALLED_FILE, PREVIOUS_FILE
from draftiqe7.updates.channel import Task, UpdateError
from draftiqe7.updates.heroes import HeroChannel


@dataclass(frozen=True)
class Attempt:
    what: str
    refused: bool
    reason: str


@dataclass(frozen=True)
class Result:
    attempts: tuple[Attempt, ...]
    untouched: bool  # the data in use and the earlier version are the same files as before

    @property
    def good(self) -> bool:
        return self.untouched and all(attempt.refused for attempt in self.attempts)


def _damaged(content: bytes) -> list[tuple[str, bytes]]:
    def changed(change) -> bytes:
        data = json.loads(content)
        change(data)
        return json.dumps(data, ensure_ascii=False).encode("utf-8")

    def half(data: dict) -> None:
        kept = {hero["id"] for hero in data["heroes"][: len(data["heroes"]) // 2]}
        data["heroes"] = [{name: value for name, value in hero.items() if name != "version_of"}
                          for hero in data["heroes"] if hero["id"] in kept]
        data["exclusive_equipment"] = [
            item for item in data.get("exclusive_equipment", []) if item["hero"] in kept]

    def stranger(data: dict) -> None:
        data["sources"].append({
            "id": "not-approved", "name": "Not approved", "attribution": "None",
            "url": "https://example.invalid", "permission": "None"})

    def no_picture(data: dict) -> None:
        data["heroes"][0]["portrait"] = {"file": "broken_test.png", "sha256": "0" * 64}

    return [
        ("A file that breaks off in the middle", content[: len(content) // 2]),
        ("Data without half of the heroes", changed(half)),
        ("Data from a source that is not approved", changed(stranger)),
        ("Data that names a picture that is not there", changed(no_picture)),
    ]


def try_broken(channel: HeroChannel, directory: Path, task: Task) -> Result:
    def files() -> list[bytes | None]:
        return [path.read_bytes() if (path := directory / name).exists() else None
                for name in (INSTALLED_FILE, PREVIOUS_FILE)]

    before = files()
    content = before[0]
    if content is None:
        raise UpdateError("There is no hero data yet that could be tested with")
    attempts = []
    for what, damaged in _damaged(content):
        task.say(what)
        task.check()
        try:
            channel.check(damaged, channel.catalog)
            attempts.append(Attempt(what, False, "It was NOT refused"))
        except UpdateError as error:
            attempts.append(Attempt(what, True, str(error)))
    return Result(tuple(attempts), files() == before)
