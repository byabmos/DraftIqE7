"""Skill texts as in World Arena: reading, joining and collecting them. Everything is invented,
and nothing uses the network."""

import gzip
import io
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest

from draftiqe7.ingest import forms, patches, skillpages
from draftiqe7.ingest.fetch import FetchError, Missing, NotApproved
from draftiqe7.ingest.heropages import Form, HeroPage, PageSkill, read_page
from draftiqe7.ingest.skillpages import SITEMAP, PageStore, Refused, addresses
from draftiqe7.models.hero import CatalogError, parse_catalog
from draftiqe7.skills.model import What, When, Who
from draftiqe7.skills.reader import read as read_hero
from draftiqe7.ui.hero_panel import Description
from draftiqe7.updates.changes import keep_forms
from draftiqe7.updates.skilltexts import SkillTexts, has_form
from hero_datasets import dataset as catalog_data
from hero_datasets import hero as catalog_hero
from test_hero_pages import page as html_page
from test_hero_pages import skill as html_skill
from test_patches import DAY, dataset, hero, notice, row
from test_skills import one as one_hero
from test_updates import START, App, clock, no_network, server, web  # noqa: F401 (fixtures)

LATE = DAY + timedelta(days=30)


def read(text):
    found = read_hero(one_hero(text))
    return found.facts, found.unread


def page(name="Sample Hero", **slots):
    """A page of three skills. `two=PageSkill(...)` for another second one."""
    plain = {word: PageSkill(slot, f"Skill {slot}", Form("Attacks the enemy."), None, None, (),
                             None) for slot, word in enumerate(("one", "two", "three"), 1)}
    return HeroPage(name, tuple((plain | slots).values()))


def skill(maxed, awakened=None, basic=None, slot=1, name="Poke", upgrades=(), **facts):
    def form(text):
        return text if text is None or isinstance(text, Form) else Form(text)
    return PageSkill(slot, name, form(maxed), form(basic), form(awakened), upgrades, None, **facts)


def joined(*skills, notices=(), read=None, **pages):
    data = dataset(hero(*skills))
    assert forms.join(data, {"sample:1": page(**pages)}) == 1
    report = patches.apply(data, list(notices), {"sample:1": read} if read else None)
    return data, report


# Joining

def test_the_awakened_form_is_the_text_and_the_others_stay_beside_it():
    data, _ = joined(("Poke", "Pokes the enemy, with a 50% chance to stun."), one=skill(
        Form("Pokes the enemy, with a 75% chance to stun.", 3, "More.", 10),
        Form("Pokes the enemy, with a 75% chance to stun. Grants an extra turn.", 3),
        Form("Pokes the enemy, with a 50% chance to stun.", 4), upgrades=("+25% chance",)))
    one, two = data["heroes"][0]["skills"][:2]
    assert one["form"] == "awakened" and one["description"].endswith("Grants an extra turn.")
    assert one["maxed"] == "Pokes the enemy, with a 75% chance to stun."
    assert one["basic"] == "Pokes the enemy, with a 50% chance to stun."
    assert one["cooldown"] == 3 and one["soulburn"] == "More. (-10 souls)"
    assert one["effects"] == ["sample:stun"] and one["enhancements"] == ["+25% chance"]
    assert one["source"] == "gachagg" == data["sources"][0]["id"]
    assert two["form"] == "maxed" and "maxed" not in two and "basic" not in two


def test_a_page_about_somebody_else_changes_nothing():
    data = dataset(hero(("Poke", "Pokes.")))
    assert forms.join(data, {"sample:1": page("Other Hero")}) == 0
    assert "form" not in data["heroes"][0]["skills"][0] and not data["sources"]


def test_how_often_stays_known_where_the_page_leaves_it_out():
    older = ("When attacked, activates Sample Wave. Sample Wave can only be activated once every "
             "3 turns. Sample Wave: Attacks all enemies.")
    data, _ = joined(("Poke", older), one=skill(
        "When attacked, activates Sample Wave.\nSample Wave: Attacks all enemies."))
    entry = data["heroes"][0]
    assert entry["skills"][0]["description"] == (
        "When attacked, activates Sample Wave. Sample Wave can only be activated once every 3 "
        "turns.\nSample Wave: Attacks all enemies.")
    assert "how often it can happen" in entry["notes"][0]
    # Another skill by now, or a page that says it itself: nothing is added.
    for text in ("Heals everybody in sight with a song.",
                 "When attacked, activates Sample Wave. Can only be activated once per turn."):
        data, _ = joined(("Poke", older), one=skill(text))
        assert data["heroes"][0]["skills"][0]["description"] == text


def test_a_skill_without_turns_is_not_surely_active():
    data = dataset(hero(("Poke", "Attacks the enemy."),
                        ("Wait", "When attacked, grants immunity.")))
    for one in data["heroes"][0]["skills"]:
        one |= {"passive": False, "cooldown": 2}
    forms.join(data, {"sample:1": page(two=skill("When attacked, grants immunity.", slot=2))})
    one, two = data["heroes"][0]["skills"][:2]
    assert one["passive"] is False and "passive" not in two and two["cooldown"] == 0


def test_after_a_rework_nothing_older_is_kept():
    data = dataset(hero(("Poke", "Pokes the enemy twice.")))
    data["heroes"][0]["skills"][0] |= {"passive": False, "cooldown": 4}
    forms.join(data, {"sample:1": page(one=skill("Grants a song to everybody around.",
                                                 name="Song"))})
    one = data["heroes"][0]["skills"][0]
    assert one["name"] == "Song" and "passive" not in one and one["cooldown"] == 0


# The publisher's notices after it

OLD, NEW = "Pokes the enemy, dispelling one buff.", "Pokes the enemy, dispelling two buffs."
AWAKE = " Grants an extra turn."


def test_a_notice_newer_than_the_page_reaches_both_forms():
    said = notice(row(OLD, NEW), row(OLD + AWAKE, NEW + AWAKE, "Poke (Awakened)"))
    data, report = joined(("Poke", OLD), notices=[said], read=DAY - timedelta(days=1),
                          one=skill(OLD, OLD + AWAKE))
    one = data["heroes"][0]["skills"][0]
    assert (one["description"], one["maxed"]) == (NEW + AWAKE, NEW)
    assert one["form"] == "awakened" and one["source"] == "steamnews" and report.updated


def test_a_page_that_has_the_notice_already_stays():
    said = notice(row(OLD, NEW), row(OLD + AWAKE, NEW + AWAKE, "Poke (Awakened)"))
    data, report = joined(("Poke", OLD), notices=[said], read=LATE, one=skill(NEW, NEW + AWAKE))
    one = data["heroes"][0]["skills"][0]
    assert one["source"] == "gachagg" and not report.updated and not report.check


def test_a_notice_about_the_other_form_never_takes_the_awakening_away():
    data, report = joined(("Poke", OLD), notices=[notice(row(OLD, NEW))],
                          read=DAY - timedelta(days=1), one=skill(OLD, OLD + AWAKE))
    one = data["heroes"][0]["skills"][0]
    assert one["description"] == OLD + AWAKE and one["maxed"] == NEW
    assert report.check and "please check in the game" in data["heroes"][0]["notes"][-1]


def test_a_doubt_counts_only_for_a_page_older_than_the_notice():
    odd = "Hugs a friend."
    for read_on, doubts in ((DAY - timedelta(days=1), 1), (LATE, 0)):
        _, report = joined(("Poke", OLD), notices=[notice(row(OLD, NEW))], read=read_on,
                           one=skill(odd))
        assert len(report.check) == doubts


def test_a_cooldown_of_a_notice_is_that_of_the_page():
    said = notice(row(OLD, OLD, extras=(("Cooldown: 4 turns", "Cooldown: 3 turns"),)))
    data, _ = joined(("Poke", OLD), notices=[said], read=DAY - timedelta(days=1), one=skill(
        Form(OLD, 4), upgrades=("-1 turn cooldown",)))
    assert data["heroes"][0]["skills"][0]["cooldown"] == 3


# The format, and going between releases

def with_forms(number=1, **skill_changes):
    return catalog_hero(number, skills=[{
        "slot": 1, "name": "Sample Strike", "description": "Sample wave attacks all enemies.",
        "form": "awakened", "maxed": "Sample wave attacks the enemy.", **skill_changes}])


def test_the_forms_are_part_of_the_format():
    found = parse_catalog(catalog_data(with_forms(), schema_version=5), approved=frozenset())
    one = found.heroes[0].skills[0]
    assert (one.form, one.maxed, one.basic) == (
        "awakened", "Sample wave attacks the enemy.", None)
    with pytest.raises(CatalogError, match="unknown form"):
        parse_catalog(catalog_data(with_forms(form="best")), approved=frozenset())
    words = Description(found.heroes[0], found).skills()
    assert "The third awakening improves this skill" in words
    assert "Before the third awakening: Sample wave attacks the enemy." in words


def test_known_texts_stay_without_the_page_unless_the_game_changed_the_hero():
    def release(*heroes, **changes):
        return catalog_data(*heroes, **changes)
    before = release(with_forms(source="sample"))
    after = release(catalog_hero(1))
    keep_forms(after, before)
    assert after["heroes"][0]["skills"] == before["heroes"][0]["skills"]
    after = release(catalog_hero(1, changes=["2026-05-01"]))
    keep_forms(after, before)
    assert "skills" not in after["heroes"][0]


# Addresses and files

def sitemap(*names):
    return "".join(f"<url><loc>{skillpages.SITEMAP.removesuffix('/sitemap.xml')}/epic-seven/"
                   f"characters/{name}</loc></url>" for name in names)


def test_each_hero_finds_its_page():
    names = {"e7:c1": "Testa", "e7:c2": "Dark Testa", "e7:c3": "Up & Down", "e7:c4": "Longer",
             "e7:c5": "Nobody", "e7:c6": "Salt and Pepper", "e7:c7": "Way Up & Down"}
    found = addresses(sitemap("testa", "dark-testa", "up", "longer-name", "someone",
                              "salt-pepper", "way-up"), names)
    assert {hero: url.rsplit("/", 1)[1] for hero, url in found.items()} == {
        "e7:c1": "testa", "e7:c2": "dark-testa", "e7:c3": "up", "e7:c4": "longer-name",
        "e7:c6": "salt-pepper", "e7:c7": "way-up"}
    assert addresses("<loc>https://example.invalid/epic-seven/characters/testa</loc>", names) == {}


def test_only_the_pages_themselves_are_asked_for():
    for url in ("https://www.gacha.gg/api/heroes", "https://www.gacha.gg/other",
                "https://example.invalid/"):
        with pytest.raises(NotApproved):
            skillpages.download(url)


def test_a_page_is_kept_as_what_it_says(tmp_path):
    store, one = PageStore(tmp_path), page(one=skill("a", "b", Form("c", 3), upgrades=("+1",)))
    store.save("e7:c1", one, DAY)
    assert store.read("e7:c1") == (one, DAY) and store.pages(["e7:c1", "e7:c2"]) == {
        "e7:c1": (one, DAY)}
    path = next((tmp_path / skillpages.FOLDER).glob("c1.json"))
    for damaged in ("{", "[]", path.read_text(encoding="utf-8").replace('"slot": 2', '"slot": 1')):
        path.write_text(damaged, encoding="utf-8")
        assert store.read("e7:c1") is None


def test_a_passive_without_a_number_has_its_place():
    html = html_page(html_skill(1), html_skill(2), html_skill(3)).replace(
        "<span>Skill 2</span>", "<span>Passive</span>")
    found = read_page(html)
    assert [one.slot for one in found.skills] == [1, 2, 3]
    assert [one.passive for one in found.skills] == [False, True, False]


# In the background

class Site:
    def __init__(self, names):
        self.pages = {name: page(name) for name in names}
        self.asked, self.failing = [], {}

    def __call__(self, url):
        name = url.rsplit("/", 1)[1]
        self.asked.append(name)
        if name in self.failing:
            raise self.failing[name]
        return sitemap(*self.pages) if url == SITEMAP else name


NAMES = [f"testa{letter}" for letter in "abcde"]


@pytest.fixture
def reader(tmp_path, clock, monkeypatch):  # noqa: F811
    site = Site(NAMES)
    monkeypatch.setattr("draftiqe7.updates.skilltexts.read_page", lambda name: site.pages[name])
    data = catalog_data(*(catalog_hero(n, name=f"Sample {n}", skills=[]) for n in range(1, 6)))
    catalog = parse_catalog(data, approved=frozenset())
    catalog = replace(catalog, heroes=tuple(
        replace(one, name=name) for one, name in zip(catalog.heroes, NAMES, strict=True)))

    def make(mine=(), popular=(), allowed=lambda: True):
        made = SkillTexts(tmp_path, lambda: made.data,
                          lambda: (mine, popular), allowed, site, clock)
        made.data, made.site, made.joined = catalog, site, []
        made.ready.connect(lambda: made.joined.append(len(site.asked)))
        return made
    return make


def steps(reader, count):
    for _ in range(count):
        reader.step()
        if reader._thread is not None:
            reader._thread.join(5)


def test_the_own_heroes_come_first_and_are_joined_at_once(reader, tmp_path):
    one = reader(mine=["sample:4", "sample:2"], popular=["sample:5", "sample:1"])
    steps(one, 10)
    assert one.site.asked == ["sitemap.xml", "testad", "testab", "testae", "testaa", "testac"]
    assert one.joined == [3, 6]  # after the own two, and after all
    again = reader(mine=["sample:4", "sample:2"])
    steps(again, 4)  # after a restart nothing is asked again, only what is not in use is joined
    assert again.site.asked == one.site.asked and again.joined == [6]


def test_without_its_notes_it_goes_by_the_pages_that_are_here(reader, tmp_path):
    one = reader()
    steps(one, 3)
    (tmp_path / "import_cache" / skillpages.FOLDER / "_state.json").write_text("{", "utf-8")
    again = reader()
    steps(again, 9)
    assert again.site.asked == ["sitemap.xml", "testaa", "testab",  # on its way
                                "sitemap.xml", *NAMES[1:]]


def test_the_state_is_said_in_a_line(reader):
    one = reader()
    assert one.status == "0 of 5 heroes as in World Arena." and one.release() is None
    steps(one, 3)
    assert one.status == "0 of 5 heroes as in World Arena, 1 more read."


@pytest.mark.parametrize(("error", "hours"), [(Refused("429"), 24), (FetchError("down"), 1)])
def test_a_refusal_ends_it_for_a_day_and_a_failure_for_an_hour(reader, clock, error,  # noqa: F811
                                                               hours):
    one = reader()
    one.site.failing["testab"] = error
    steps(one, 8)
    assert one.site.asked == ["sitemap.xml", "testaa", "testab"]
    assert "pause" in one.status
    clock.forward(hours=hours, minutes=-1)
    steps(reader(), 3)  # also after a restart
    assert len(one.site.asked) == 3
    one.site.failing.clear()
    clock.forward(minutes=2)
    steps(one, 8)
    assert len(one.site.asked) >= 6 and one.site.asked[-1] == "testae"


def test_a_page_that_is_missing_or_about_somebody_else_is_passed_over(reader):
    one = reader()
    one.site.failing["testaa"] = Missing("404")
    one.site.pages["testab"] = page("Somebody Else")
    steps(one, 10)
    assert one.site.asked == ["sitemap.xml", *NAMES] and one.joined == [6]
    assert PageStore(one._store._folder.parent).read("sample:2") is None


def test_a_site_in_another_shape_is_left_alone(reader):
    one = reader()
    for name in NAMES[:3]:
        one.site.failing[name] = Missing("404")
    steps(one, 10)
    assert len(one.site.asked) == 4 and "pause" in one.status


def test_a_page_is_read_again_after_sixty_days_or_a_notice(reader, clock):  # noqa: F811
    one = reader()
    steps(one, 10)
    clock.forward(days=2)
    steps(one, 3)
    assert len(one.site.asked) == 6
    one.data = replace(one.data, heroes=tuple(
        replace(found, changes=(START.date() + timedelta(days=1),)) if found.id == "sample:3"
        else found for found in one.data.heroes))
    steps(one, 3)
    assert one.site.asked[6:] == ["testac"]
    clock.forward(days=61)
    steps(one, 10)
    assert len(one.site.asked) == 7 + 1 + 5


def test_nothing_is_asked_while_it_is_not_allowed(reader):
    one = reader(allowed=lambda: False)
    steps(one, 3)
    assert not one.site.asked


# With the other updates

@pytest.fixture
def app(tmp_path, server, clock):  # noqa: F811
    made = App(tmp_path, server, clock)
    yield made
    made.updates.close()
    made.connection.close()


def test_pages_come_into_use_without_asking_anybody(app, tmp_path, server, clock):  # noqa: F811
    app.check()
    asked, fingerprint = len(server.asked), app.file()
    app.updates.take_texts()
    app.settle()
    assert app.file() == fingerprint  # no page yet
    path = tmp_path / "hero_data" / "heroes.json"  # as an older app has left it
    path.write_text(path.read_text("utf-8").replace('"schema_version": 5', '"schema_version": 4'),
                    "utf-8")
    improved = skill("Hits the enemy.", "Hits the enemy twice.", name="Hit")
    PageStore(tmp_path / "import_cache").save("e7:c1901", page("Testa", one=improved),
                                              clock().date())
    app.updates.take_texts()
    app.settle()
    one = next(found for found in app.heroes.catalog.heroes if found.name == "Testa")
    assert one.skills[0].description == "Hits the enemy twice." and has_form(one)
    assert len(server.asked) == asked and "Skill texts updated" in app.said
    assert app.heroes.earlier() is not None  # there is a way back
    clock.forward(days=1)
    app.by_itself()  # the daily check says the same, so nothing is installed again
    assert app.last().result == "unchanged"
    assert has_form(next(h for h in app.heroes.catalog.heroes if h.name == "Testa"))


def test_going_back_stops_the_reading(app, tmp_path, clock):  # noqa: F811
    assert not app.updates.reads_texts  # no heroes yet
    app.check()
    assert app.updates.reads_texts
    PageStore(tmp_path / "import_cache").save("e7:c1901", page("Testa"), clock().date())
    app.updates.take_texts()
    app.settle()
    app.updates.go_back()
    app.settle()
    assert not app.updates.reads_texts
    before = app.file()
    app.updates.take_texts()
    app.settle()
    assert app.file() == before


# What the pages word differently

@pytest.mark.parametrize(("text", "what", "who", "when"), [
    ("When an ally suffers an attack that targets all enemies, grants 30.0% damage reduction.",
     What.LESS_DAMAGE, Who.ALLY, When.ATTACKED_WITH_ALL),
    ("Grants 30% damage share from the damage received by the ally in the back row.",
     What.DAMAGE_SHARE, Who.BACK_ALLY, When.ALWAYS),
    ("Consumes 20% of the current Health of the ally granted sample, granting immunity to all "
     "other allies for 2 turns.", What.HEALTH_COST, Who.ALLY, When.USE),
    ("Resets this skill's cooldown when an enemy is defeated.", What.COOLDOWN_RESET, Who.SELF,
     When.KILLS),
    ("When successfully evading, at the moment of being attacked, increases Combat Readiness of "
     "the caster by 20%.", What.PUSH, Who.SELF, When.EVADES),
])
def test_wordings_of_the_pages(text, what, who, when):
    (first, *_), unread = read(text)
    assert (first.what, first.who, first.when) == (what, who, when) and not unread


def test_for_allies_that_are_not_dead_means_all_allies():
    found, unread = read("Revives all dead allies. For allies that are not dead, dispels all "
                         "debuffs before recovering Health proportional to the caster's max "
                         "Health.")
    assert not unread and [fact.who for fact in found] == [
        Who.DEAD_ALLIES, Who.ALLIES, Who.ALLIES]


def test_a_changed_skill_is_the_skill_then():
    found, unread = read("Attacks the enemy. At the start of the turn, when Focus is full, changes "
                         "to Sample Wave.\nSample Wave: Attacks all enemies.")
    assert not unread and found[-1].who is Who.ENEMIES
    assert found[-1].when is When.USE and found[-1].if_ == "when focus is full"


def test_a_buff_explained_in_the_text_holds_for_whoever_has_it():
    found, unread = read("Grants sample might to the foremost ally for 3 turns. Sample Might "
                         "(Undispellable) - Increases Speed by 100%.")
    assert not unread and (found[-1].what, found[-1].who, found[-1].amount) == (
        What.STAT_UP, Who.FRONT_ALLY, 100) and found[-1].if_ == "with sample might"


def test_what_is_set_off_by_something_unread_says_so():
    found, unread = read("After juggling some frogs, activates Sample Wave and removes all frogs."
                         "\nSample Wave: Attacks all enemies.")
    assert unread and found[-1].when is When.OTHER and "does not understand" in found[-1].if_


def test_the_list_of_all_addresses_may_be_as_large_as_it_really_is(monkeypatch):
    """The first start on the owner's PC, 2026-12-26: 4.4 MB were more than the app took."""
    class Answer(io.BytesIO):
        headers = {"Content-Encoding": "gzip"}

    def served(size):
        body = gzip.compress(b"<loc>" + b" " * size + b"</loc>")
        opener = SimpleNamespace(open=lambda *_, **__: Answer(body))
        monkeypatch.setattr(skillpages.urllib.request, "build_opener", lambda *_: opener)
        return skillpages.download(skillpages.SITEMAP)

    assert len(served(9_000_000)) > 9_000_000  # twice of today
    with pytest.raises(FetchError, match="Too large"):
        served(skillpages.MAX_BYTES)
