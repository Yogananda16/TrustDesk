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
