"""EKOS RFC 0320 §4.3 (P7.14): Superset's security manager with the console's groups applied at
remote-user sign-in (see ``ekos_superset.remote_user.EkosProxyUser``). Set as
``CUSTOM_SECURITY_MANAGER``, Superset's documented hook: nothing of Superset's is replaced."""

from __future__ import annotations

from superset.security import SupersetSecurityManager

from ekos_superset.remote_user import GROUPS_ENV


class EkosSecurityManager(SupersetSecurityManager):
    """Remote-user sign-in that also applies the console's groups through Flask-AppBuilder's own
    ``AUTH_ROLES_MAPPING``: on a user's first sign-in, and at every sign-in with
    ``AUTH_ROLES_SYNC_AT_LOGIN``. A user none of whose groups is mapped keeps the registration
    role.

    Superset registers its own login page in place of Flask-AppBuilder's, and that page never reads
    ``REMOTE_USER``: both of Superset's views are left out, so Flask-AppBuilder's remote-user view
    signs the person in, and nobody registers themselves (the console decides who exists)."""

    register_superset_auth_view = False
    register_superset_registeruser_view = False

    def auth_user_remote_user(self, username):
        from flask import request

        user = super().auth_user_remote_user(username)
        if user is None or not self.auth_roles_mapping:
            return user
        groups = request.environ.get(GROUPS_ENV) or []
        mapped = self.get_roles_from_keys(groups)
        if not mapped:
            return user
        first = (user.login_count or 0) <= 1
        if first or self.auth_roles_sync_at_login:
            user.roles = list(mapped)
            self.update_user(user)
        return user
