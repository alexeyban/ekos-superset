"""EKOS RFC 0320 §4.3 (P7.14): Superset trusts the console's /bi/ proxy, and only it."""

from ekos_superset.remote_user import GROUPS_ENV, EkosProxyUser, proxy_user

SECRET = "s3cret-shared-with-the-proxy"


def run(environ: dict, secret: str = SECRET) -> dict:
    seen: dict = {}

    def app(env, _start):
        seen.update(env)
        return []

    EkosProxyUser(app, secret=secret)(environ, lambda *a: None)
    return seen


def headers(**extra) -> dict:
    return {
        "HTTP_X_EKOS_PROXY": SECRET,
        "HTTP_X_EKOS_USER": "sub-ann@acme.io",
        "HTTP_X_EKOS_GROUPS": "bi-admins, finance",
        **extra,
    }


def test_the_proxy_with_its_secret_signs_the_person_in() -> None:
    env = run(headers())
    assert env["REMOTE_USER"] == "sub-ann@acme.io"
    assert env[GROUPS_ENV] == ["bi-admins", "finance"]
    for k in ("HTTP_X_EKOS_PROXY", "HTTP_X_EKOS_USER", "HTTP_X_EKOS_GROUPS"):
        assert k not in env, "the headers go no further, the secret least of all"


def test_a_forged_header_without_the_secret_is_no_one() -> None:
    for env in (
        run({"HTTP_X_EKOS_USER": "admin"}),
        run(headers(HTTP_X_EKOS_PROXY="guess")),
        run(headers(), secret=""),  # a Superset without the secret trusts nothing
        run({**headers(), "REMOTE_USER": "admin"}, secret="other"),
    ):
        assert "REMOTE_USER" not in env and GROUPS_ENV not in env


def test_an_odd_user_or_group_is_dropped() -> None:
    assert proxy_user(headers(HTTP_X_EKOS_USER="ann\nX: y"), SECRET) is None
    assert proxy_user(headers(HTTP_X_EKOS_USER=""), SECRET) is None
    user, groups = proxy_user(headers(HTTP_X_EKOS_GROUPS="ok,bad\x00,also ok"), SECRET)
    assert groups == ["ok", "also ok"]
    assert proxy_user(headers(HTTP_X_EKOS_USER="google-oauth2|1234"), SECRET)[0] == "google-oauth2|1234"


def test_flask_appbuilders_remote_user_view_signs_in_not_supersets_login_page() -> None:
    from ekos_superset.security import EkosSecurityManager

    assert EkosSecurityManager.register_superset_auth_view is False
    assert EkosSecurityManager.register_superset_registeruser_view is False
