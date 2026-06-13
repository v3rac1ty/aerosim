import time

import pytest

from app.config import Settings
from app.security import create_token, decode_token, user_from_token_string


def _settings() -> Settings:
    s = Settings()
    s.jwt_secret = "test-secret"
    s.jwt_expire_minutes = 60
    return s


def test_token_roundtrip():
    s = _settings()
    token = create_token("alice", s)
    claims = decode_token(token, s)
    assert claims["sub"] == "alice"


def test_tampered_signature_rejected():
    s = _settings()
    token = create_token("alice", s)
    tampered = token[:-2] + ("aa" if not token.endswith("aa") else "bb")
    with pytest.raises(ValueError):
        decode_token(tampered, s)


def test_wrong_secret_rejected():
    token = create_token("alice", _settings())
    other = _settings()
    other.jwt_secret = "different"
    with pytest.raises(ValueError):
        decode_token(token, other)


def test_expired_rejected():
    s = _settings()
    s.jwt_expire_minutes = -1  # already expired
    token = create_token("bob", s)
    time.sleep(0.01)
    with pytest.raises(ValueError):
        decode_token(token, s)


def test_ws_auth_anonymous_when_not_required():
    s = _settings()
    s.auth_required = False
    assert user_from_token_string(None, s) == "anonymous"


def test_ws_auth_required_rejects_missing():
    s = _settings()
    s.auth_required = True
    with pytest.raises(ValueError):
        user_from_token_string(None, s)
