# KRISHIVED — SMS OTP Provider Configuration Guide (Phase 4.4)

## Current Status
- **Status:** **Not configured** (`sms_otp_configured: false` on `GET /api/health`).
- **Active implementation:** `UnconfiguredOTPProvider` in `backend/app/core/otp.py`.
- **Current mobile login behavior:** Indian mobile numbers (`+91XXXXXXXXXX`) authenticate with the user's **password** and remain explicitly marked **`Not Verified` / `असत्यापित`**. Unverified numbers are **never** used for account recovery.

## Provider-Independent Interface (`backend/app/core/otp.py`)
```python
class OTPProvider(ABC):
    @property
    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    def send_otp(self, mobile_e164: str, code: str) -> OTPDispatchResult: ...
```

## Planned Environment Variables (Do Not Commit Secrets)
| Variable | Purpose |
|---|---|
| `KRISHIVED_SMS_PROVIDER` | Provider key (e.g., `msg91`, `twilio`, or empty for unconfigured) |
| `KRISHIVED_SMS_API_KEY` | Provider API key stored in secrets manager / server env only |
| `KRISHIVED_SMS_SENDER_ID` | DLT-approved Indian Sender ID / header (required in India by TRAI) |
| `KRISHIVED_SMS_TEMPLATE_ID` | DLT-registered OTP message template ID |

## Mandatory Security Requirements Before Enabling OTP
1. Generate 6-digit OTPs via `secrets.randbelow(10**6)` and store **only** a salted SHA-256 hash (`expires_at <= 5–10 min`, single-use `consumed_at`).
2. Enforce `RATE_LIMIT_POLICIES["otp_request"]` (`3 / 600s`) and `RATE_LIMIT_POLICIES["otp_verify"]` (`5 / 600s`) backed by shared Redis in multi-worker production.
3. **Never** log OTP codes or return them in API responses.
4. Set `users.mobile_verified = True` **only** after successful hash comparison against a non-expired, unconsumed challenge.
5. Enforce HTTPS (`KRISHIVED_SESSION_COOKIE_SECURE=true`) in production.
6. Verify DLT registration & sender template compliance before dispatching SMS to Indian carriers.
