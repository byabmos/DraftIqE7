import os
import sys

# Lets interface tests run without a screen.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    # Without a screen Qt finds no fonts on Windows. Text would be measured as boxes twice as
    # wide as what a player sees.
    os.environ.setdefault(
        "QT_QPA_FONTDIR", os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"))

import pytest  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from draftiqe7.access import public_keys  # noqa: E402
from draftiqe7.ui import motion  # noqa: E402
from draftiqe7.ui.draft_page import DraftPage  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def qt_app():
    yield QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def no_access_keys_set_up(monkeypatch, tmp_path_factory):
    """Once the owner has put a public key into the app, the tests must not be asked for a key."""
    empty = tmp_path_factory.mktemp("access") / "public_keys.json"
    empty.write_text('{"format": 1, "keys": []}', encoding="ascii")
    monkeypatch.setattr(public_keys, "FILE", empty)


@pytest.fixture(autouse=True)
def animations_allowed(monkeypatch):
    """The tests must not depend on whether this PC has its animation effects on.

    test_motion.py sets the other answer where it matters.
    """
    monkeypatch.setattr(motion, "_system_allows", lambda: True)
    monkeypatch.setattr(motion, "_checked", (-10.0, True))


@pytest.fixture(autouse=True)
def no_leftover_windows(qt_app):
    """Without an event loop, deleteLater does nothing and every test gets slower."""
    yield
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture(autouse=True)
def draft_page_opens_with(request, monkeypatch):
    """The tests of the detailed draft screen open that screen. In the app every draft begins
    in Live mode, which test_live_view.py and test_journey.py use from beginning to end."""
    live = request.module.__name__ in ("test_live_view", "test_journey")
    monkeypatch.setattr(DraftPage, "live_first", live)
