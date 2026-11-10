"""Unit tests for PIN authentication and session management."""

from pathlib import Path
import time
import pytest

from security.authentication.pin import PinAuthenticator
from security.authentication.session import AuthSession


class TestPinAuthenticator:
    def test_pin_setup_and_verification(self):
        auth = PinAuthenticator()
        assert not auth.is_initialized

        # Reject invalid pins
        with pytest.raises(ValueError):
            auth.setup_pin("")
        with pytest.raises(ValueError):
            auth.setup_pin("123")  # Less than 4 characters

        # Setup valid pin
        assert auth.setup_pin("2026")
        assert auth.is_initialized

        # Verify correct and incorrect
        assert auth.verify("2026")
        assert not auth.verify("0000")

    def test_rate_limited_lockout(self):
        auth = PinAuthenticator(max_attempts=3, lockout_duration_seconds=1.0)
        auth.setup_pin("1234")

        assert not auth.is_locked_out()
        assert auth.remaining_lockout_seconds() == 0.0

        # 2 failures do not lock out
        assert not auth.verify("0001")
        assert not auth.verify("0002")
        assert not auth.is_locked_out()

        # 3rd failure triggers lockout
        assert not auth.verify("0003")
        assert auth.is_locked_out()
        assert auth.remaining_lockout_seconds() > 0.0

        # While locked, even correct PIN is rejected
        assert not auth.verify("1234")

        # After lockout duration passes, lockout expires
        time.sleep(1.1)
        assert not auth.is_locked_out()
        assert auth.verify("1234")

    def test_change_pin(self):
        auth = PinAuthenticator()
        auth.setup_pin("1111")

        # Wrong old pin fails
        assert not auth.change_pin("0000", "2222")
        assert auth.verify("1111")

        # Correct old pin succeeds
        assert auth.change_pin("1111", "2222")
        assert not auth.verify("1111")
        assert auth.verify("2222")

    def test_persistence(self, tmp_path: Path):
        meta_file = tmp_path / "auth.meta"
        auth = PinAuthenticator()
        auth.setup_pin("4321")
        auth.save_to_file(meta_file)

        loaded = PinAuthenticator.load_from_file(meta_file)
        assert loaded.is_initialized
        assert loaded.verify("4321")
        assert not loaded.verify("9999")


class TestAuthSession:
    def test_session_lifecycle(self):
        auth = PinAuthenticator()
        auth.setup_pin("5555")
        session = AuthSession(authenticator=auth, ttl_seconds=1.0)

        assert not session.is_authenticated

        # Wrong pin fails
        assert not session.authenticate("0000")
        assert not session.is_authenticated

        # Correct pin authenticates
        assert session.authenticate("5555")
        assert session.is_authenticated
        assert session.remaining_seconds > 0.0

        # Invalidate explicitly
        session.invalidate()
        assert not session.is_authenticated
        assert session.remaining_seconds == 0.0

    def test_session_expiration(self):
        auth = PinAuthenticator()
        auth.setup_pin("5555")
        session = AuthSession(authenticator=auth, ttl_seconds=0.5)

        assert session.authenticate("5555")
        assert session.is_authenticated

        # Wait for TTL to expire
        time.sleep(0.6)
        assert not session.is_authenticated

    def test_session_touch_extends(self):
        auth = PinAuthenticator()
        auth.setup_pin("5555")
        session = AuthSession(authenticator=auth, ttl_seconds=0.8)

        assert session.authenticate("5555")
        time.sleep(0.5)
        # Touch extends session
        session.touch()
        time.sleep(0.5)
        # Should still be active because of touch
        assert session.is_authenticated

