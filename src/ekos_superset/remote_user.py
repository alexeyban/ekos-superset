"""Sign-in done by Azure Container Apps in front of Superset (EKOS RFC 0251).

With Container Apps' authentication set to require sign-in, every request that reaches Superset
carries ``X-MS-CLIENT-PRINCIPAL-IDP`` and ``X-MS-CLIENT-PRINCIPAL-NAME``, which Container Apps strips
from outside requests. This WSGI middleware turns them into ``REMOTE_USER`` (``<idp>:<name>``, lower
case) for Flask-AppBuilder's ``AUTH_REMOTE_USER``; anything a client sent as ``REMOTE_USER`` is
dropped first. Without both headers there is no user.

``superset_config.py``::

    from flask_appbuilder.security.manager import AUTH_REMOTE_USER
    from ekos_superset.remote_user import PlatformUser
    AUTH_TYPE = AUTH_REMOTE_USER
    AUTH_USER_REGISTRATION = True
    AUTH_USER_REGISTRATION_ROLE = "EkosPublic"
    ADDITIONAL_MIDDLEWARE = [PlatformUser]
"""

from __future__ import annotations

import re

_PART = re.compile(r"^[A-Za-z0-9._@+-]{1,200}$")


def platform_user(environ: dict) -> str | None:
    """``<idp>:<name>`` from the platform's headers, or None when either is missing or odd."""
    idp = str(environ.get("HTTP_X_MS_CLIENT_PRINCIPAL_IDP", "")).strip().lower()
    name = str(environ.get("HTTP_X_MS_CLIENT_PRINCIPAL_NAME", "")).strip().lower()
    if not idp or not name or not _PART.match(idp) or not _PART.match(name):
        return None
    return f"{idp}:{name}"


class PlatformUser:
    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        environ.pop("REMOTE_USER", None)
        user = platform_user(environ)
        if user is not None:
            environ["REMOTE_USER"] = user
        return self.app(environ, start_response)


# ── EKOS RFC 0320 §4.3 (P7.14): sign-in by the EKOS console's /bi/ proxy ─────────────────────
#
# The console signs the person in and reverse-proxies Superset at /bi/. For each request of a
# signed-in person it sets ``X-EKOS-User`` (their console subject), ``X-EKOS-Groups`` (comma list)
# and ``X-EKOS-Proxy`` (a secret shared with this middleware). Superset must be reachable only
# through the proxy; the secret is the second line: a request without it, or with a wrong one, has
# no user, whatever else it carries. ``superset_config.py``::
#
#     from flask_appbuilder.security.manager import AUTH_REMOTE_USER
#     from ekos_superset.remote_user import EkosProxyUser
#     from ekos_superset.security import EkosSecurityManager
#     AUTH_TYPE = AUTH_REMOTE_USER
#     CUSTOM_SECURITY_MANAGER = EkosSecurityManager
#     ADDITIONAL_MIDDLEWARE = [EkosProxyUser]        # reads EKOS_BI_PROXY_SECRET from the environment
#     AUTH_USER_REGISTRATION = True
#     AUTH_USER_REGISTRATION_ROLE = "Gamma"
#     AUTH_ROLES_MAPPING = {"bi-admins": ["Admin"]}  # console groups → Superset roles
#     AUTH_ROLES_SYNC_AT_LOGIN = True
#     RECAPTCHA_PUBLIC_KEY = ""   # Superset 6.1 reads it on every page once registration is on
#     SESSION_COOKIE_NAME = "ekos_bi_session"
#     SESSION_COOKIE_PATH = "/bi"

import hmac as _hmac
import os as _os

# Console subjects: OIDC `sub` values (Entra GUIDs, Google numbers, `google-oauth2|123`), e-mail
# addresses, `local`.
_SUBJECT = re.compile(r"^[A-Za-z0-9._@+:|-]{1,200}$")
_GROUP = re.compile(r"^[A-Za-z0-9._@+:/ -]{1,200}$")
GROUPS_ENV = "EKOS_GROUPS"


def proxy_user(environ: dict, secret: str) -> tuple[str, list[str]] | None:
    """The console's user and groups when the request carries the shared secret; None otherwise.
    Without a configured secret nothing is trusted (fails closed)."""
    given = str(environ.get("HTTP_X_EKOS_PROXY", ""))
    if not secret or not given or not _hmac.compare_digest(given.encode(), secret.encode()):
        return None
    user = str(environ.get("HTTP_X_EKOS_USER", "")).strip()
    if not _SUBJECT.match(user):
        return None
    groups = [
        g.strip()
        for g in str(environ.get("HTTP_X_EKOS_GROUPS", "")).split(",")
        if g.strip() and _GROUP.match(g.strip())
    ]
    return user, groups


class EkosProxyUser:
    """WSGI middleware: the console proxy's identity headers → ``REMOTE_USER`` and the groups;
    every identity a client sent itself is dropped first, the secret too."""

    def __init__(self, app, secret: str | None = None):
        self.app = app
        self.secret = secret if secret is not None else _os.environ.get("EKOS_BI_PROXY_SECRET", "")

    def __call__(self, environ, start_response):
        found = proxy_user(environ, self.secret)
        for key in ("REMOTE_USER", GROUPS_ENV, "HTTP_X_EKOS_PROXY", "HTTP_X_EKOS_USER", "HTTP_X_EKOS_GROUPS"):
            environ.pop(key, None)
        if found is not None:
            environ["REMOTE_USER"], groups = found
            environ[GROUPS_ENV] = groups
        return self.app(environ, start_response)
