"""EKOS RFC 0318 §5.1 (P7.15): Superset connects to the EKOS SQL endpoint as the person's role."""

import types

import pytest
from flask import Flask
from sqlalchemy.engine.url import make_url

from ekos_superset.endpoint import choose, endpoint_user

ROLES = {"ekos:stewards": ("stewards", "PW_STEWARDS"), "ekos:analysts": ("analysts", "PW_ANALYSTS")}


def test_the_first_mapped_role_wins_else_the_default() -> None:
    assert choose(["Gamma", "ekos:analysts"], ROLES, ("bi", "PW_BI")) == ("analysts", "PW_ANALYSTS")
    assert choose(["ekos:analysts", "ekos:stewards"], ROLES, None) == ("stewards", "PW_STEWARDS")
    assert choose(["Gamma"], ROLES, ("bi", "PW_BI")) == ("bi", "PW_BI")
    assert choose(["Gamma"], ROLES, None) is None


class Users:
    def __init__(self, roles: dict[str, list[str]]):
        self.roles = roles

    def find_user(self, username: str):
        names = self.roles.get(username)
        if names is None:
            return None
        return types.SimpleNamespace(roles=[types.SimpleNamespace(name=n) for n in names])


@pytest.fixture
def app(monkeypatch):
    a = Flask("t")
    a.config.update(
        EKOS_ENDPOINT_ADDRESSES=["127.0.0.1:5433"],
        EKOS_ENDPOINT_ROLES=ROLES,
        EKOS_ENDPOINT_DEFAULT=("bi", "PW_BI"),
    )
    for k, v in {"PW_STEWARDS": "s", "PW_ANALYSTS": "a", "PW_BI": "b"}.items():
        monkeypatch.setenv(k, v)
    with a.app_context():
        yield a


def test_an_endpoint_connection_takes_the_persons_role(app) -> None:
    url = make_url("postgresql+psycopg2://superset:shared@127.0.0.1:5433/iceberg")
    users = Users({"ann": ["Gamma", "ekos:analysts"], "bob": ["Gamma"]})
    got, _ = endpoint_user(url, {}, "ann", users, None)
    assert (got.username, got.password) == ("analysts", "a")
    got, _ = endpoint_user(url, {}, "bob", users, None)
    assert (got.username, got.password) == ("bi", "b"), "no mapped role: the most restricted"
    got, _ = endpoint_user(url, {}, None, users, None)
    assert got.username == "bi", "a background job has no person: the default"


def test_another_database_is_left_as_it_is(app) -> None:
    url = make_url("duckdb:////marts/marts.duckdb")
    got, params = endpoint_user(url, {"x": 1}, "ann", Users({"ann": ["ekos:analysts"]}), None)
    assert got is url and params == {"x": 1}


def test_a_missing_password_refuses_rather_than_falls_back(app, monkeypatch) -> None:
    monkeypatch.delenv("PW_ANALYSTS")
    url = make_url("postgresql+psycopg2://superset:shared@127.0.0.1:5433/iceberg")
    with pytest.raises(PermissionError):
        endpoint_user(url, {}, "ann", Users({"ann": ["ekos:analysts"]}), None)
