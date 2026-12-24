"""EKOS RFC 0318 §5.1, RFC 0320 §4.3 (P7.15): Superset reads the EKOS SQL endpoint as the person's role.

The endpoint applies the catalog's policies — row filters and column masks per role, labelled columns masked
unless granted — for every client. Superset gets the same answer as any other client by connecting with the
endpoint user of the signed-in person's role. ``DB_CONNECTION_MUTATOR`` is Superset's documented hook for this;
nothing of Superset's is replaced. ``superset_config.py``::

    from ekos_superset.endpoint import endpoint_user as DB_CONNECTION_MUTATOR
    EKOS_ENDPOINT_ADDRESSES = ["127.0.0.1:5433"]          # which connections are the endpoint
    EKOS_ENDPOINT_ROLES = {                               # Superset role → endpoint user, its password variable
        "ekos:stewards": ("stewards", "EKOS_LAKE_STEWARDS_PASSWORD"),
        "ekos:analysts": ("analysts", "EKOS_LAKE_ANALYSTS_PASSWORD"),
    }
    EKOS_ENDPOINT_DEFAULT = ("bi", "EKOS_LAKE_BI_PASSWORD")  # anyone else: the most restricted role

The first role of ``EKOS_ENDPOINT_ROLES`` (in its order) the person holds decides. A connection to any other
database is left as it is.
"""

from __future__ import annotations

import os
from typing import Any


def _address(url: Any) -> str:
    return f"{url.host}:{url.port or 5432}"


def choose(roles: list[str], mapping: dict, default: tuple | None) -> tuple | None:
    """The endpoint user for someone holding ``roles``: the first of ``mapping`` they hold, else ``default``."""
    held = set(roles)
    for role, user in mapping.items():
        if role in held:
            return tuple(user)
    return tuple(default) if default else None


def endpoint_user(url, params, username, security_manager, source):  # noqa: ARG001 — Superset's signature
    """Superset's ``DB_CONNECTION_MUTATOR``: ``(url, params)``, with the endpoint's user and password set for a
    connection to the EKOS SQL endpoint."""
    from flask import current_app

    config = current_app.config
    if _address(url) not in set(config.get("EKOS_ENDPOINT_ADDRESSES", [])):
        return url, params
    roles: list[str] = []
    if username:
        user = security_manager.find_user(username=username)
        roles = [r.name for r in (user.roles if user else [])]
    chosen = choose(roles, config.get("EKOS_ENDPOINT_ROLES", {}), config.get("EKOS_ENDPOINT_DEFAULT"))
    if chosen is None:
        raise PermissionError("no EKOS endpoint user for this person: set EKOS_ENDPOINT_DEFAULT")
    name, password_env = chosen
    password = os.environ.get(password_env)
    if not password:
        raise PermissionError(f"{password_env} is not set for the EKOS endpoint user {name}")
    return url.set(username=name, password=password), params
