# SPDX-License-Identifier: MIT
"""The registration that replaces the fork's patch (EKOS RFC 0319 §4.2)."""

import sys
from types import SimpleNamespace

from ekos_superset import register as reg


class _AppBuilder:
    def __init__(self):
        self.apis, self.views = [], []

    def add_api(self, api):
        self.apis.append(api)

    def add_view(self, view, name, **kw):
        self.views.append((view, name, kw))


class _App:
    def __init__(self, enabled):
        self.config = {"EKOS_AI_ENABLED": enabled}

    def app_context(self):
        class _Ctx:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        return _Ctx()


def test_nothing_is_registered_unless_enabled(monkeypatch):
    ab = _AppBuilder()
    monkeypatch.setattr("superset.extensions.appbuilder", ab)
    reg.register(_App(False))
    assert ab.apis == [] and ab.views == []


def test_the_api_and_the_ask_page_are_registered_when_enabled(monkeypatch):
    # Superset's views import only inside a running app; the real module is registered on a running Superset by
    # the image check (README, "Verify"). Here a stand-in shows what is registered and how.
    api = SimpleNamespace(EkosAIRestApi=object(), EkosAIView=object())
    monkeypatch.setitem(sys.modules, "ekos_superset.api", api)
    ab = _AppBuilder()
    monkeypatch.setattr("superset.extensions.appbuilder", ab)
    reg.register(_App(True))

    assert ab.apis == [api.EkosAIRestApi]
    assert [(v, n) for v, n, _ in ab.views] == [(api.EkosAIView, "Ask (AI)")]
    assert ab.views[0][2]["icon"] == "fa-comments"
