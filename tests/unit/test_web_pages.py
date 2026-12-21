"""The pages are plain files, so tests check what could break without a browser:
every page is served, every script a page loads exists, and no page builds HTML
from server text."""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import STATIC_DIR, create_app

client = TestClient(create_app(Settings(environment="test", database_url=None)))


def test_every_page_loads_only_scripts_and_styles_that_exist():
    pages = sorted(Path(STATIC_DIR).glob("*.html"))
    assert pages
    for page in pages:
        for ref in re.findall(r'(?:src|href)="(/app/[^"]+)"', page.read_text()):
            assert client.get(ref).status_code == 200, f"{page.name} -> {ref}"


def test_scripts_never_write_server_text_as_html():
    for script in Path(STATIC_DIR).glob("*.js"):
        text = script.read_text()
        assert "innerHTML" not in text and "insertAdjacentHTML" not in text, script.name


def test_every_module_a_script_imports_exists():
    for script in Path(STATIC_DIR).glob("*.js"):
        for ref in re.findall(r'from "(/app/[^"]+)"', script.read_text()):
            assert client.get(ref).status_code == 200, f"{script.name} -> {ref}"


WORDS_KEPT_OFF_SCREEN = re.compile(
    r"\bstaff \d|\bsynthetic\b|\btoken\b|\bserver\b|\bid\b|permission|\.read\b", re.I
)


def test_sentences_on_screen_use_plain_words():
    # A sentence shown to people starts with a capital letter and has a space in it.
    # None may mention staff numbers, record ids, tokens, servers or permission codes.
    for script in Path(STATIC_DIR).glob("*.js"):
        for a, b in re.findall(
            r'"([A-Z][^"\n]* [^"\n]*)"|`([A-Z][^`]* [^`]*)`', script.read_text()
        ):
            assert not WORDS_KEPT_OFF_SCREEN.search(a + b), (script.name, a + b)


def test_pages_tell_the_browser_to_check_for_a_newer_copy():
    # Otherwise a browser can pair new HTML with a stylesheet from an older version.
    for path in ("/app/", "/app/app.css", "/app/main.js"):
        assert client.get(path).headers["cache-control"] == "no-cache", path


def test_contact_links_open_safely_in_a_new_tab():
    text = (Path(STATIC_DIR) / "core.js").read_text()
    assert 'target: "_blank", rel: "noopener noreferrer"' in text
    assert "https://github.com/Yogananda16/TrustDesk" in text
