"""The one place where a Warfare Rule of a match changes the advice.

From Champion on every match has such a rule. Which rules there are, and what each does, is
being researched; until it is confirmed nothing here knows one, and the advice says so. When
they are known they are read from data with source, season and date, and enter here:

- `roles`: a rule may give a hero a role, or take the worth of one away,
- `reasons`: what a rule makes better or worse about a hero, for picks and for bans alike.

Everything that judges a hero asks these two, so no other file needs to know about the rules.
"""

from draftiqe7.coach.model import Reason
from draftiqe7.coach.roles import RoleFinding


def known(rule: str | None) -> bool:
    """Whether the advice can take this rule into account."""
    return False


def roles(rule: str | None, hero: str, found: tuple[RoleFinding, ...]
          ) -> tuple[RoleFinding, ...]:
    """The roles of a hero under this rule."""
    return found


def reasons(rule: str | None, hero: str) -> tuple[Reason, ...]:
    """What the rule makes of a hero, for whoever picks it. Below 0 is against it."""
    return ()
