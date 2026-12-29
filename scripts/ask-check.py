#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Ask a question on a running Superset's Ask page in a real browser, and check where the page's requests go.

Superset may be served at the site root or under a prefix (SUPERSET_APP_ROOT; `/bi` behind the EKOS console).
Under a prefix, a request or a link built from the site root leaves Superset: the Ask page answered "Request
failed" to every question until this was checked (EKOS RFC 0320, P7.14 opened pages but asked nothing).

    scripts/ask-check.py --page http://127.0.0.1:8000/bi/ekos-ai/ --signin "<one-time sign-in URL>" \
        --sql "What are our total sales?" --dashboard "Sales per month"
    ASK_CHECK_PASSWORD=… scripts/ask-check.py --page http://127.0.0.1:8088/ekos-ai/ --login analyst --sql "…"

The app root is the page's path without `/ekos-ai/`. The run fails when:

- a request of the page to its own origin has a path outside the app root;
- the page shows "Request failed", or the Ask API answers anything but 200;
- the "Open dashboard" link does not start with the app root exactly once, or the dashboard does not open.

A model that builds no dashboard leaves the link unchecked: the run says so and exits 3, never 0. With
`--stub-dashboard <id>` the answer of the dashboard request is replaced by the server's answer shape for an
existing dashboard (the path inside Superset, as `service.py` returns it), so the link is checked where no model
can build one; the output names it as a stub. Needs Playwright (`pip install playwright`, Chromium).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from urllib.parse import urlsplit

from playwright.sync_api import Page, sync_playwright

FAILED = "Request failed"


def app_root(page_url: str) -> str:
    path = urlsplit(page_url).path
    if not path.endswith("/ekos-ai/"):
        sys.exit("--page must be the Ask page: <origin><app root>/ekos-ai/")
    return path[: -len("/ekos-ai/")]


def under(root: str, path: str) -> bool:
    return not root or path == root or path.startswith(root + "/")


class Check:
    def __init__(self, page: Page, page_url: str) -> None:
        self.page, self.url = page, page_url
        parts = urlsplit(page_url)
        self.origin, self.root = f"{parts.scheme}://{parts.netloc}", app_root(page_url)
        self.outside: list[str] = []
        self.api: list[tuple[str, int]] = []
        self.problems: list[str] = []
        self.watching = False
        page.on("request", self._request)
        page.on("response", self._response)

    def _request(self, request) -> None:  # noqa: ANN001 - Playwright's type
        # Only what a page of this Superset asks for: the console's own pages around it call the console.
        parts, frame = urlsplit(request.url), urlsplit(request.frame.url)
        from_superset = f"{frame.scheme}://{frame.netloc}" == self.origin and under(self.root, frame.path)
        if (self.watching and from_superset and f"{parts.scheme}://{parts.netloc}" == self.origin
                and not under(self.root, parts.path)):
            self.outside.append(f"{request.method} {parts.path} (from {frame.path})")

    def _response(self, response) -> None:  # noqa: ANN001
        path = urlsplit(response.url).path
        if "/api/v1/ekos_ai/" in path or path.endswith("/api/v1/security/csrf_token/"):
            self.api.append((path, response.status))

    def open(self) -> None:
        self.watching = True
        self.page.goto(self.url)
        self.page.get_by_text("Ask your data").first.wait_for(timeout=60_000)
        self.page.wait_for_timeout(1500)   # the sources request

    def ask(self, button: str, question: str, wait_seconds: int) -> str:
        page = self.page
        page.fill("#q", question)
        page.click("#" + button)
        page.wait_for_timeout(1000)
        for _ in range(wait_seconds):
            if not page.inner_text("#busy").strip() and page.inner_text("#out").strip():
                break
            page.wait_for_timeout(1000)
        else:
            self.problems.append(f"{button}: no answer in {wait_seconds} s")
        text = page.inner_text("#out")
        if FAILED in text:
            self.problems.append(f"{button}: the page shows \"{FAILED}\"")
        return text

    def api_answered(self, kind: str) -> None:
        want = f"{self.root}/api/v1/ekos_ai/{kind}"
        got = [status for path, status in self.api if path == want]
        if not got or got[-1] != 200:
            self.problems.append(f"{want}: answered {got[-1] if got else 'nothing'} (every Ask call: {self.api})")

    def follow_dashboard(self) -> str | None:
        link = self.page.locator("#out a", has_text="Open dashboard")
        if link.count() == 0:
            return None
        href = link.first.get_attribute("href") or ""
        want = self.root + "/superset/dashboard/"
        if not href.startswith(want) or (self.root and href.startswith(self.root + self.root + "/")):
            self.problems.append(f"the dashboard link is {href!r}: not under the app root {self.root!r} exactly once")
            return href
        with self.page.expect_navigation(timeout=120_000) as nav:
            link.first.click()
        status = nav.value.status if nav.value else None
        self.page.wait_for_timeout(4000)
        landed = urlsplit(self.page.url).path
        if status != 200 or not landed.startswith(want):
            self.problems.append(f"the dashboard link {href!r} answered {status} and landed on {landed!r}")
        return href


def stub(page: Page, root: str, dashboard: int) -> None:
    """Answer the dashboard request with the server's shape for an existing dashboard (service.py's `url`)."""
    body = {"result": {"status": "ok", "dashboard_id": dashboard, "url": f"/superset/dashboard/{dashboard}/",
                       "title": f"dashboard {dashboard} (stub)", "charts": [], "explanation": "stubbed answer"}}
    page.route(f"**{root}/api/v1/ekos_ai/dashboard",
               lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(body)))


def sign_in(page: Page, args: argparse.Namespace, origin: str, root: str) -> None:
    if args.signin:
        page.goto(args.signin)
        page.wait_for_load_state("networkidle")
    if args.login:
        page.goto(f"{origin}{root}/login/")
        page.fill('input[name="username"], [data-test="username-input"]', args.login)
        page.fill('input[name="password"], [data-test="password-input"]', os.environ["ASK_CHECK_PASSWORD"])
        page.click('[data-test="login-button"], button[type="submit"], input[type="submit"]')
        page.wait_for_timeout(3000)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--page", required=True, help="the Ask page: <origin><app root>/ekos-ai/")
    ap.add_argument("--signin", help="a URL that signs the browser in (the console's one-time sign-in URL)")
    ap.add_argument("--login", help="a Superset user for the login form; the password is in ASK_CHECK_PASSWORD")
    ap.add_argument("--sql", help='a question for "Answer with SQL"')
    ap.add_argument("--dashboard", help='a question for "Build a dashboard"')
    ap.add_argument("--stub-dashboard", type=int, metavar="ID",
                    help="check the dashboard link against a stubbed answer naming this existing dashboard")
    ap.add_argument("--wait", type=int, default=600, help="seconds to wait for one answer")
    ap.add_argument("--shots", help="a directory for a screenshot after each step")
    args = ap.parse_args()

    parts = urlsplit(args.page)
    origin, root = f"{parts.scheme}://{parts.netloc}", app_root(args.page)
    unchecked = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        sign_in(page, args, origin, root)
        check = Check(page, args.page)

        def shot(name: str) -> None:
            if args.shots:
                os.makedirs(args.shots, exist_ok=True)
                page.screenshot(path=os.path.join(args.shots, name + ".png"), full_page=True)

        print(f"page {args.page}  (app root {root or '/'!r})")
        check.open()
        if args.sql:
            text = check.ask("sql", args.sql, args.wait)
            check.api_answered("sql")
            shot("sql")
            print(f"--- Answer with SQL: {args.sql}\n{text[:800]}")
        if args.dashboard:
            text = check.ask("dash", args.dashboard, args.wait)
            check.api_answered("dashboard")
            shot("dashboard")
            print(f"--- Build a dashboard: {args.dashboard}\n{text[:800]}")
            href = check.follow_dashboard()
            shot("dashboard-opened")
            if href is None:
                unchecked.append("the model built no dashboard: the dashboard link was not checked")
            else:
                print(f"dashboard link {href} -> {urlsplit(page.url).path}")
        if args.stub_dashboard is not None:
            check.open()
            stub(page, root, args.stub_dashboard)
            check.ask("dash", "stub", 30)
            href = check.follow_dashboard()
            shot("dashboard-stub-opened")
            if href is None:
                check.problems.append("the stubbed answer showed no dashboard link")
            else:
                unchecked = []
                print(f"dashboard link (STUBBED answer, real page and real dashboard) {href} -> {urlsplit(page.url).path}")
        browser.close()

    for path in sorted(set(check.outside)):
        check.problems.append(f"a request left the app root: {path}")
    print("Ask calls: " + ", ".join(f"{p} {s}" for p, s in check.api))
    for problem in check.problems:
        print("FAIL: " + problem)
    for note in unchecked:
        print("NOT CHECKED: " + note)
    if check.problems:
        return 1
    if unchecked:
        return 3
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
