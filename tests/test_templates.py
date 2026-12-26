# SPDX-License-Identifier: MIT
"""The Ask page must run under Superset's default CSP (Talisman: script-src 'self' 'strict-dynamic' 'nonce-…'):
an inline <script> without the request's nonce is blocked by the browser, and the page's buttons do nothing."""

import re
from pathlib import Path

import ekos_superset

TEMPLATES = Path(ekos_superset.__file__).resolve().parent / "templates"


def test_every_inline_script_carries_the_csp_nonce() -> None:
    pages = list(TEMPLATES.rglob("*.html"))
    assert pages, "no ekos_superset templates found"
    for page in pages:
        for tag in re.findall(r"<script\b[^>]*>", page.read_text()):
            if "src=" in tag:
                continue
            assert "csp_nonce()" in tag, f"{page.name}: inline script without the CSP nonce: {tag}"


def test_no_page_calls_an_api_path_from_the_site_root() -> None:
    """Under SUPERSET_APP_ROOT (/bi behind the EKOS console) a request to "/api/…" leaves Superset: the Ask page
    answered "Request failed" to every question. Every request is built from the app root."""
    for page in TEMPLATES.rglob("*.html"):
        text = page.read_text()
        assert not re.search(r"""fetch\(\s*["']/""", text), f"{page.name}: a request from the site root"
        if "fetch(" in text:
            assert "request.script_root" in text, f"{page.name}: requests do not use the app root"
