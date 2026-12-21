"""Transactional mail for authenticated sign-ins. Never log a key or recipient."""
import logging
import secrets
from datetime import datetime, timedelta, timezone
from html import escape

import httpx
from email_validator import EmailNotValidError, validate_email

from .config import settings

logger = logging.getLogger("uvicorn.error")
_BREVO = "https://api.brevo.com/v3"
_IST = timezone(timedelta(hours=5, minutes=30))


def _sender() -> str:
    if not settings.brevo_api_key.strip():
        return ""
    try:
        return validate_email(settings.brevo_from_email.strip(), check_deliverability=False).normalized
    except EmailNotValidError:
        return ""


def _headers() -> dict[str, str]:
    return {"api-key": settings.brevo_api_key.strip(), "accept": "application/json"}


def check_sender() -> None:
    """Check sender readiness in the service log without sending a test email."""
    sender = _sender()
    if not sender:
        logger.warning("FinTract mail: check BREVO_API_KEY and BREVO_FROM_EMAIL.")
        return
    try:
        response = httpx.get(f"{_BREVO}/senders", headers=_headers(), timeout=5)
        if response.status_code != 200:
            logger.warning("FinTract mail: sender lookup returned HTTP %s.", response.status_code)
            return
        senders = response.json()["senders"]
        if any(s["email"].casefold() == sender.casefold() and s["active"] is True for s in senders):
            logger.info("FinTract mail: verified active sender.")
        else:
            logger.warning("FinTract mail: configured sender was not found among active senders.")
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        logger.warning("FinTract mail: sender lookup unavailable.")


def _send(recipient: str, subject: str, title: str, detail: str, advice: str, event_id: str) -> bool:
    sender = _sender()
    if not sender:
        logger.warning("FinTract mail: sender configuration missing or invalid.")
        return False
    html = (
        '<!doctype html><html lang="en"><body style="margin:0;background:#0e0f11;color:#fcf9f4">'
        '<div style="max-width:520px;margin:auto;padding:38px 24px;font:16px/1.6 Arial,sans-serif">'
        '<strong style="color:#eac897;font-size:22px">FinTract</strong>'
        f'<h1 style="font:normal 32px/1.2 Georgia,serif">{escape(title)}</h1>'
        f'<p>{escape(detail)}</p>'
        f'<p style="border-top:1px solid #333335;padding-top:18px;color:#c5c1ba">{escape(advice)}</p>'
        '</div></body></html>'
    )
    payload = {
        "sender": {"name": "FinTract", "email": sender},
        "to": [{"email": recipient}],
        "subject": subject,
        "textContent": f"{title}\n\n{detail}\n\n{advice}",
        "htmlContent": html,
        "headers": {"idempotencyKey": event_id},
    }
    try:
        response = httpx.post(f"{_BREVO}/smtp/email", headers=_headers(), json=payload, timeout=8)
        if response.status_code == 201:
            logger.info("FinTract mail: email accepted by provider.")
            return True
        logger.warning("FinTract mail: email rejected (HTTP %s).", response.status_code)
    except (httpx.HTTPError, ValueError):
        logger.warning("FinTract mail: could not reach provider.")
    return False


def send_inbox_code(recipient: str, code: str) -> bool:
    return _send(
        recipient, "Your FinTract verification code", f"Your code is {code}",
        "Enter this code in FinTract within 10 minutes to verify your email address.",
        "Never share this code. If you didn’t request it, you can ignore this email.",
        secrets.token_hex(16),
    )


def send_login_alert(recipient: str, via_google: bool, when: datetime, event_id: str) -> bool:
    stamp = when.astimezone(_IST).strftime("%d %b %Y at %I:%M %p IST")
    method = "Google" if via_google else "your FinTract password"
    advice = "If this was you, no action is needed. If you don’t recognize this sign-in, "
    advice += ("review your Google Account security immediately." if via_google else
               "reset your FinTract password and secure your email account.")
    return _send(
        recipient, "New sign-in to FinTract", "You’ve signed in to FinTract.",
        f"You signed in with {method} on {stamp}.", advice, event_id,
    )


def send_reset_code(recipient: str, code: str) -> bool:
    return _send(
        recipient, "Reset your FinTract password", f"Your reset code is {code}",
        "Enter this code in FinTract within 10 minutes to choose a new password.",
        "Never share this code. If you didn’t request a reset, ignore this email. Your password is unchanged.",
        secrets.token_hex(16),
    )


def send_password_changed(recipient: str) -> bool:
    return _send(
        recipient, "Your FinTract password changed", "Your password was reset.",
        "We signed out every device. Use your new password the next time you log in.",
        "If this wasn’t you, secure your email account and reset your FinTract password immediately.",
        secrets.token_hex(16),
    )
