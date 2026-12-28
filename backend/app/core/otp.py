"""
Provider-independent SMS OTP architecture interface.

NO SMS provider credentials are configured in Phase 4.2.
- UnconfiguredOTPProvider NEVER generates fake OTPs, NEVER logs secrets, and NEVER marks a mobile verified.
- A real provider (e.g., MSG91, Twilio, AWS SNS) can implement OTPProvider later and be wired via
  KRISHIVED_SMS_PROVIDER without modifying auth routers or database schema.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class OTPDispatchResult:
    configured: bool
    sent: bool
    reason: str


class OTPProvider(ABC):
    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """True only when real SMS provider credentials are present and usable."""

    @abstractmethod
    def send_otp(self, mobile_e164: str, code: str) -> OTPDispatchResult:
        """Dispatch a one-time verification code through the configured SMS provider."""


class UnconfiguredOTPProvider(OTPProvider):
    """Honest default provider when no SMS gateway is configured."""

    @property
    def is_configured(self) -> bool:
        return False

    def send_otp(self, mobile_e164: str, code: str) -> OTPDispatchResult:
        # Deliberately never logs or exposes code/mobile and never fakes delivery.
        return OTPDispatchResult(
            configured=False,
            sent=False,
            reason="SMS OTP provider is not configured on this server. Phone verification and phone-based recovery are unavailable.",
        )


def get_otp_provider() -> OTPProvider:
    return UnconfiguredOTPProvider()
