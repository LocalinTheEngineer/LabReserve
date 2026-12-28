"""Web UI delivery, accessibility markers and security headers - Weeks 3 & 9 (Member B)."""

from __future__ import annotations

from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"


def test_root_redirects_to_ui(client) -> None:
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code in (302, 307) and resp.headers["location"] == "/ui/"


def test_ui_is_served_with_assets(client) -> None:
    page = client.get("/ui/")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert client.get("/ui/app.js").status_code == 200
    assert client.get("/ui/styles.css").status_code == 200


def test_ui_has_basic_accessibility_markers() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert '<html lang="tr">' in html
    assert 'class="skip-link" href="#main"' in html
    assert '<main id="main"' in html
    assert 'aria-label="Ana menü"' in html
    assert 'aria-live="polite"' in html
    assert html.count("<label for=") >= 6  # every input labelled
    assert 'scope="col"' in html


def test_ui_implements_four_states_and_avoids_innerhtml() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    for state in ('"loading"', '"empty"', '"error"', '"success"'):
        assert state in js
    assert 'setAttribute("role", "alert")' in js
    assert "aria-busy" in js
    assert ".innerHTML" not in js  # XSS hardening: textContent only


def test_security_headers_present(client) -> None:
    resp = client.get("/ui/")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
    api = client.get("/api/v1/resources")
    assert api.headers["Cache-Control"] == "no-store"


def test_swagger_docs_still_work(client) -> None:
    resp = client.get("/docs")
    assert resp.status_code == 200
    assert "Content-Security-Policy" not in resp.headers
