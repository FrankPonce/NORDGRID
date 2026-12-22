"""The web app's catch-all route: only files inside the build, and a page that is never served stale."""

import pytest
from fastapi.testclient import TestClient

from nordgrid.api import app as api

pytestmark = pytest.mark.skipif(not api._DIST.exists(), reason="web app not built")


@pytest.mark.parametrize(
    "path",
    ["..%2f..%2f..%2fREADME.md", "..%5c..%5c..%5cREADME.md", "models/..%2f..%2f..%2f..%2fREADME.md"],
)
def test_encoded_parent_paths_never_leave_the_build(path):
    r = TestClient(api.app).get(f"/{path}")
    assert "Run it" not in r.text
    assert r.text.lstrip().lower().startswith("<!doctype html>")


def test_page_is_revalidated_and_files_are_served():
    c = TestClient(api.app)
    assert c.get("/").headers["cache-control"] == "no-cache"
    assert c.get("/favicon.svg").headers["content-type"].startswith("image/svg")


@pytest.mark.parametrize("path", ["/deck", "/deck/"])
def test_the_slides_are_served(path):
    if not (api._DIST / "deck" / "index.html").exists():
        pytest.skip("web app built before the slides")
    assert "<title>NORDGRID: slides</title>" in TestClient(api.app).get(path).text
