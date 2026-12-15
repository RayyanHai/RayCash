"""Tests for the logging redactor.

We don't test that logging WORKS (that's structlog's job). We test that
sensitive keys are masked, because that's the only thing we customized
and the only thing whose failure would cause a real security incident.
"""

from app.core.logging import _redact_sensitive


def test_redacts_known_sensitive_keys() -> None:
    event = {
        "event": "user.created",
        "access_token": "should-be-hidden",
        "password": "also-hidden",
        "email": "fine@example.com",
    }
    result = _redact_sensitive(None, "info", event)
    assert result["access_token"] == "***"
    assert result["password"] == "***"
    assert result["email"] == "fine@example.com"
    assert result["event"] == "user.created"


def test_redacts_case_insensitively() -> None:
    event = {"Access_Token": "x", "API_KEY": "y"}
    result = _redact_sensitive(None, "info", event)
    assert result["Access_Token"] == "***"
    assert result["API_KEY"] == "***"


def test_leaves_unrelated_keys_alone() -> None:
    event = {"user_id": "abc", "duration_ms": 42}
    result = _redact_sensitive(None, "info", event)
    assert result == {"user_id": "abc", "duration_ms": 42}
