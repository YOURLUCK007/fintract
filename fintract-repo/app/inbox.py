"""One-time mailbox proof for addresses entered on the password form."""
import hmac
import secrets
import time

from email_validator import EmailNotValidError, validate_email
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .mail import send_inbox_code
from .models import InboxVerification, User
from .utils import RateLimiter

DEMO_EMAIL = "demo@fintract.app"
_sends = RateLimiter(8, 3600)
_per_inbox = RateLimiter(5, 3600)
_EXPIRY = 600
_RESEND = 60


def is_gmail(email: str) -> bool:
    return email.lower().endswith(("@gmail.com", "@googlemail.com"))


def account_address(email: str) -> str:
    # Preserve the local part on other domains, including case-sensitive mailboxes.
    return email.lower() if is_gmail(email) or email.casefold() == DEMO_EMAIL else email


def typed_address(value: str) -> str:
    try:
        return validate_email(value.strip(), check_deliverability=False).normalized
    except EmailNotValidError:
        raise HTTPException(400, "Enter a valid email address, like name@example.com.") from None


def check_mail_domain(email: str) -> None:
    # DNS checks the domain’s mail routing. A transient DNS timeout
    # leaves delivery unknown in email-validator. The inbox code is still required.
    try:
        validate_email(email, check_deliverability=True, timeout=2)
    except EmailNotValidError:
        raise HTTPException(400, "This domain can’t receive email. Check the part after @.") from None


def mailbox_key(email: str) -> str:
    return _digest("mailbox:" + account_address(email))


def _digest(value: str) -> str:
    return hmac.digest(settings.secret_key.encode(), value.encode(), "sha256").hex()


def pending_verification(wait: int = _RESEND) -> JSONResponse:
    return JSONResponse({"verification_required": True, "resend_after": wait},
                        status_code=202, headers={"Cache-Control": "no-store"})


def check_inbox(
    db: Session, email: str, user_id: int | None, code: str | None, ip: str,
) -> JSONResponse | InboxVerification | None:
    """Return a response to pause login, or a locked row to confirm in the user transaction."""
    email = account_address(email)
    if email == DEMO_EMAIL:
        return None
    mailbox = mailbox_key(email)
    row = db.query(InboxVerification).filter_by(mailbox=mailbox).with_for_update().first()
    if user_id is not None and row and row.verified_user_id == user_id:
        return None

    now = int(time.time())
    age = now - row.sent_at if row else _EXPIRY
    purpose = f"fintract:{mailbox}:{user_id or 'new'}:"
    if code:
        if (not row or not row.code_digest or age >= _EXPIRY or row.attempts_left < 1):
            raise HTTPException(400, "That code is no longer valid. Request a new code.")
        if not hmac.compare_digest(row.code_digest, _digest(purpose + code)):
            row.attempts_left -= 1
            db.commit()
            raise HTTPException(400, "Incorrect code. Check your inbox and try again.")
        return row

    if age < _RESEND:
        return pending_verification(_RESEND - age)
    # Group Gmail aliases for throttling only. They remain separate login addresses.
    inbox = email.casefold()
    if is_gmail(email):
        inbox = inbox.split("@")[0].split("+")[0].replace(".", "")
    if not _sends.allow(ip) or not _per_inbox.allow(_digest(inbox)):
        raise HTTPException(429, "Too many code requests. Try again later or use Google.")
    check_mail_domain(email)
    # Drop expired, unclaimed challenges. Completed inbox proofs stay with their account.
    db.query(InboxVerification).filter(
        InboxVerification.verified_user_id.is_(None),
        InboxVerification.sent_at < now - _EXPIRY,
        InboxVerification.mailbox != mailbox,
    ).delete(synchronize_session=False)
    code = f"{secrets.randbelow(1_000_000):06d}"
    digest = _digest(purpose + code)
    if not row:
        row = InboxVerification(mailbox=mailbox)
        db.add(row)
    row.sent_at = now
    row.code_digest = digest
    row.attempts_left = 5
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return pending_verification(_RESEND)

    if not send_inbox_code(email, code):
        db.query(InboxVerification).filter_by(mailbox=mailbox, code_digest=digest).update(
            {"sent_at": 0, "code_digest": None, "attempts_left": 0})
        db.commit()
        raise HTTPException(503, "We couldn’t send a code. Check the email address and try again later.")
    return pending_verification(_RESEND)


def confirm_inbox(row: InboxVerification | None, user: User) -> None:
    if row is not None:
        row.verified_user_id = user.id
        row.code_digest = None
        row.attempts_left = 0
        user.is_verified = True
        user.verification_token = None
