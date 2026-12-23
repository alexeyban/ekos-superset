# SPDX-License-Identifier: MIT
"""Registers EKOS's API and the Ask (AI) page on a running Superset app (EKOS RFC 0319 §4.2).

Superset calls ``FLASK_APP_MUTATOR`` with the app once it is built. This does what the fork's one patched
upstream file did (seven lines in ``superset/initialization/__init__.py``), so the image carries no change to
Superset itself. Nothing is registered unless ``EKOS_AI_ENABLED`` is set, as before.
"""

from __future__ import annotations

from typing import Any


def register(app: Any) -> None:
    """Add ``EkosAIRestApi`` and the "Ask (AI)" view when ``EKOS_AI_ENABLED`` is true."""
    if not app.config.get("EKOS_AI_ENABLED"):
        return
    from flask_babel import lazy_gettext as _
    from superset.extensions import appbuilder

    from ekos_superset.api import EkosAIRestApi, EkosAIView

    with app.app_context():
        appbuilder.add_api(EkosAIRestApi)
        appbuilder.add_view(EkosAIView, "Ask (AI)", label=_("Ask (AI)"), icon="fa-comments", category="")
