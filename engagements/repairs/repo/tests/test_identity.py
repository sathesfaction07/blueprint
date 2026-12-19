"""Tokens, and the settings a deployment needs before the gateway starts."""

import asyncio
import json
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from repairs_line import server
from repairs_line.identity import JwtTokens, token_hash

ISSUER, AUDIENCE = "https://login.example.com", "https://gateway.example.com/mcp"
EDGE = "gateway.internal.example.com"


@pytest.fixture(scope="module")
def keys():
    return [rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2)]


def first(agreed):
    """The first identity, as a token names it, with its binding when it is bound."""
    who = next(iter(agreed.identities.values()))
    return who, ({who.bound_to: who.examples[0]} if who.bound_to else {})


@pytest.fixture
def check(agreed, keys):
    provider = SimpleNamespace(
        get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=keys[0].public_key())
    )
    tokens = JwtTokens(agreed, ISSUER, AUDIENCE, provider)

    def run(key=None, drop="", **changed):
        claims = {"iss": ISSUER, "aud": AUDIENCE, "exp": time.time() + 60}
        claims |= {"sub": first(agreed)[0].name} | first(agreed)[1] | changed
        claims.pop(drop, None)
        token = jwt.encode(claims, key or keys[0], algorithm="RS256")
        return asyncio.run(tokens.identify(token))

    return run


def test_the_providers_token_names_the_identity(check, agreed):
    who, binding = first(agreed)
    assert check().name == who.name
    assert check().binding == binding.get(who.bound_to, "")


def test_a_bound_identity_needs_its_claim(check, agreed):
    who, _ = first(agreed)
    if not who.bound_to:
        pytest.skip("the first identity is not bound")
    assert check(drop=who.bound_to) is None
    assert check(**{who.bound_to: ""}) is None


def test_other_tokens_are_refused(check, keys):
    assert check(key=keys[1]) is None
    assert check(iss="https://elsewhere.example.com") is None
    assert check(aud="https://other.example.com/mcp") is None
    assert check(exp=time.time() - 60) is None
    assert check(sub="nobody") is None
    for claim in ("exp", "sub", "aud", "iss"):
        assert check(drop=claim) is None


def entry(agreed):
    who, binding = first(agreed)
    return {"identity": who.name, "binding": binding[who.bound_to]} if binding else who.name


def deployed(monkeypatch, root, tmp_path, agreed, **changed):
    (tmp_path / "tokens.json").write_text(
        json.dumps({token_hash("a-token"): entry(agreed)}), "utf-8"
    )
    settings = {
        "CONFIG_DIR": str(root / "config"),
        "RESOURCE_URL": AUDIENCE,
        "TOKENS_FILE": str(tmp_path / "tokens.json"),
        "ALLOWED_HOSTS": EDGE,
        "SAMPLE_BACKEND": "1",
        "JWT_ISSUER": "",
    } | changed
    for name, value in settings.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    return server.from_env()


def ask(app, host, token="a-token"):
    with TestClient(app, base_url=f"https://{host}") as client:
        return client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        ).status_code


@pytest.mark.parametrize(
    ("host", "status"),
    [("gateway.example.com", 200), (EDGE, 200), ("elsewhere.example.com", 421)],
)
def test_a_deployed_gateway_answers_to_its_own_names(
    monkeypatch, root, tmp_path, agreed, host, status
):
    """A gateway tested only on localhost can refuse every request once it is deployed."""
    assert ask(deployed(monkeypatch, root, tmp_path, agreed), host) == status


def test_health_checks_need_no_token_and_no_known_host(monkeypatch, root, tmp_path, agreed):
    app = deployed(monkeypatch, root, tmp_path, agreed)
    with TestClient(app, base_url="http://10.1.2.3:8080") as client:
        assert client.get("/healthz").json() == {"status": "ok", "contract": agreed.digest}


@pytest.mark.parametrize("missing", ["RESOURCE_URL", "TOKENS_FILE"])
def test_it_does_not_start_half_configured(monkeypatch, root, tmp_path, agreed, missing):
    with pytest.raises(KeyError):
        deployed(monkeypatch, root, tmp_path, agreed, **{missing: None})
