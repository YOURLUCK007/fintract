"""One-time mailbox proof for Gmail addresses entered on the password form."""
import hmac
import secrets
import time

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .mail import send_inbox_code
from .models import GmailVerification, User
from .utils import RateLimiter

_sends = RateLimiter(8, 3600)
_per_inbox = RateLimiter(5, 3600)
_EXPIRY = 600
_RESEND = 60


def is_gmail(email: str) -> bool:
    return email.lower().endswith(("@gmail.com", "@googlemail.com"))


def _digest(value: str) -> str:
    return hmac.digest(settings.secret_key.encode(), value.encode(), "sha256").hex()


def _pending(wait: int) -> JSONResponse:
    return JSONResponse({"verification_required": True, "resend_after": wait},
                        status_code=202, headers={"Cache-Control": "no-store"})


def check_inbox(
    db: Session, email: str, user_id: int | None, code: str | None, ip: str,
) -> JSONResponse | GmailVerification | None:
    """Return a response to pause login, or a locked row to confirm in the user transaction."""
    if not is_gmail(email):
        return None
    email = email.lower()
    mailbox = _digest(f"mailbox:{email}")
    row = db.query(GmailVerification).filter_by(mailbox=mailbox).with_for_update().first()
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
        return _pending(_RESEND - age)
    # Group Gmail aliases for throttling only. They remain separate login addresses.
    inbox = email.split("@")[0].split("+")[0].replace(".", "")
    if not _sends.allow(ip) or not _per_inbox.allow(_digest(inbox)):
        raise HTTPException(429, "Too many code requests. Try again later or use Google.")
    # Drop expired, unclaimed challenges. Completed inbox proofs stay with their account.
    db.query(GmailVerification).filter(
        GmailVerification.verified_user_id.is_(None),
        GmailVerification.sent_at < now - _EXPIRY,
        GmailVerification.mailbox != mailbox,
    ).delete(synchronize_session=False)
    code = f"{secrets.randbelow(1_000_000):06d}"
    digest = _digest(purpose + code)
    if not row:
        row = GmailVerification(mailbox=mailbox)
        db.add(row)
    row.sent_at = now
    row.code_digest = digest
    row.attempts_left = 5
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _pending(_RESEND)

    if not send_inbox_code(email, code):
        db.query(GmailVerification).filter_by(mailbox=mailbox, code_digest=digest).update(
            {"sent_at": 0, "code_digest": None, "attempts_left": 0})
        db.commit()
        raise HTTPException(503, "We couldn’t send a code. Try Continue with Google or try again later.")
    return _pending(_RESEND)


def confirm_inbox(row: GmailVerification | None, user: User) -> None:
    if row is not None:
        row.verified_user_id = user.id
        row.code_digest = None
        row.attempts_left = 0
        user.is_verified = True
        user.verification_token = None
