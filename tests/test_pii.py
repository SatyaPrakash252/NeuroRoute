"""NeuroRoute — Tests for PII shield."""

from __future__ import annotations

from backend.core.pii import PIIShield


class TestPIIShield:
    """Test PII redaction across all supported patterns."""

    def setup_method(self) -> None:
        self.shield = PIIShield()

    # --- Email ---
    def test_redacts_email(self) -> None:
        result = self.shield.redact("Contact john.doe@example.com for help")
        assert "[REDACTED_EMAIL]" in result.redacted_text
        assert "john.doe@example.com" not in result.redacted_text
        assert result.pii_found

    def test_redacts_multiple_emails(self) -> None:
        result = self.shield.redact("Send to a@b.com and c@d.org")
        assert result.count == 2
        assert "a@b.com" not in result.redacted_text
        assert "c@d.org" not in result.redacted_text

    # --- Phone ---
    def test_redacts_us_phone(self) -> None:
        result = self.shield.redact("Call me at (555) 123-4567")
        assert "[REDACTED_PHONE]" in result.redacted_text
        assert "123-4567" not in result.redacted_text

    def test_redacts_indian_phone(self) -> None:
        result = self.shield.redact("My number is +91 9876543210")
        assert "[REDACTED_PHONE]" in result.redacted_text
        assert "9876543210" not in result.redacted_text

    # --- IP Address ---
    def test_redacts_ip_address(self) -> None:
        result = self.shield.redact("Server is at 192.168.1.100")
        assert "[REDACTED_IP_ADDRESS]" in result.redacted_text
        assert "192.168.1.100" not in result.redacted_text

    def test_ignores_localhost(self) -> None:
        result = self.shield.redact("Running on 127.0.0.1")
        # Localhost is excluded
        assert "127.0.0.1" in result.redacted_text

    # --- Credit Card ---
    def test_redacts_credit_card(self) -> None:
        # This passes Luhn check
        self.shield.redact("Card: 4532 0151 2345 6789")
        # The match might or might not be valid per Luhn
        # Test with a known-valid number
        result2 = self.shield.redact("Card: 4111 1111 1111 1111")
        assert "[REDACTED_CREDIT_CARD]" in result2.redacted_text

    # --- SSN ---
    def test_redacts_ssn(self) -> None:
        result = self.shield.redact("SSN: 123-45-6789")
        assert "[REDACTED_SSN]" in result.redacted_text
        assert "123-45-6789" not in result.redacted_text

    def test_ignores_invalid_ssn(self) -> None:
        # SSN cannot start with 000
        result = self.shield.redact("Number: 000-12-3456")
        assert "000-12-3456" in result.redacted_text  # Not redacted

    # --- Mixed ---
    def test_redacts_mixed_pii(self) -> None:
        text = "Email john@test.com, call (555) 123-4567, SSN 234-56-7890"
        result = self.shield.redact(text)
        assert result.pii_found
        assert result.count >= 3
        assert "john@test.com" not in result.redacted_text
        assert "123-4567" not in result.redacted_text
        assert "234-56-7890" not in result.redacted_text

    # --- No PII ---
    def test_no_pii(self) -> None:
        result = self.shield.redact("What is the capital of France?")
        assert not result.pii_found
        assert result.count == 0
        assert result.redacted_text == "What is the capital of France?"

    # --- contains_pii quick check ---
    def test_contains_pii_quick_check(self) -> None:
        assert self.shield.contains_pii("email@test.com")
        assert not self.shield.contains_pii("Hello world")

    # --- Preserves non-PII content ---
    def test_preserves_surrounding_text(self) -> None:
        result = self.shield.redact("Before john@test.com after")
        assert result.redacted_text.startswith("Before ")
        assert result.redacted_text.endswith(" after")
