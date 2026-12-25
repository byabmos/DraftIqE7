"""The reader of hero pages, with an invented page of the same shape."""

import pytest

from draftiqe7.ingest.heropages import PageError, read_page


def skill(slot, head="", text="Sample blade attacks the enemy.", more=""):
    head = f"<p>{head}</p>" if head else ""
    return (f'<li><div><img src="/img/dm/skills/sk_{slot}.webp"/><div><div>'
            f"<h3>Sample Skill {slot}</h3><span>Skill {slot}</span></div>{head}</div></div>"
            f"<div><p>{text}</p>{more}</div></li>")


def page(*skills, title="<h1>Sample Hero</h1>"):
    return (f"<html>{title}<h2>Sample</h2><p>Skill 1 is no skill here.</p><h2>Skills</h2><ul>"
            f"{''.join(skills)}</ul><h2>Imprint</h2><p>Sample</p><h3>Sample</h3></html>")


FULL = page(
    skill(1, "gains 1 Soul"),
    skill(2, "Cooldown <!-- -->3<!-- --> turns (<!-- -->4<!-- --> before enhancement), gains 2 Souls",
          "Has a <span>90%</span> chance to stun.\nSample Wave: Attacks all enemies .",
          "<p><span>Soul Burn (<!-- -->10<!-- --> Souls):</span> <!-- -->Sample &amp; more.</p>"
          "<ol><li><span>+<!-- -->1</span> <!-- -->+15% effect chance</li>"
          "<li><span>+<!-- -->2</span> <!-- -->-1 turn cooldown</li></ol>"
          "<details><summary>Before enhancement</summary><p>Has a <span>75%</span> chance to "
          "stun.</p></details>"
          "<div><h4>After awakening stage <!-- -->3</h4><p>Cooldown 3 turns</p><p>Has a "
          "<span>90%</span> chance to stun. Grants an extra turn.</p></div>"
          "<ul><li><span>Stun</span><span> Cannot act.</span></li></ul>"),
    skill(3), skill(4, text=""))


def test_a_skill_is_read_in_all_its_forms():
    found = read_page(FULL)
    assert found.name == "Sample Hero" and [one.slot for one in found.skills] == [1, 2, 3]
    two = found.skills[1]
    assert (two.name, two.souls) == ("Sample Skill 2", 2)
    assert two.maxed.description == "Has a 90% chance to stun.\nSample Wave: Attacks all enemies."
    assert (two.maxed.cooldown, two.maxed.soulburn, two.maxed.soulburn_cost) == (
        3, "Sample & more.", 10)
    assert (two.basic.description, two.basic.cooldown) == ("Has a 75% chance to stun.", 4)
    assert two.awakened.description == "Has a 90% chance to stun. Grants an extra turn."
    assert two.final is two.awakened and two.awakened.cooldown == 3
    assert two.upgrades == ("+15% effect chance", "-1 turn cooldown")


def test_a_skill_that_no_awakening_improves_stays_as_it_is_with_all_upgrades():
    one = read_page(FULL).skills[0]
    assert one.awakened is None and one.basic is None and one.final is one.maxed
    assert one.maxed.cooldown is None and one.souls == 1


@pytest.mark.parametrize("html", [
    "", "<html>Sample</html>", page(skill(1), skill(2)),  # one is missing
    page(skill(1), skill(2), skill(3), title=""),  # of nobody
    page(skill(1), skill(2, text=""), skill(3)), FULL[:len(FULL) // 2]])
def test_a_page_of_another_shape_is_refused_whole(html):
    with pytest.raises(PageError):
        read_page(html)
