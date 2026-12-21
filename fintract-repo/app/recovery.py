"""Single-use email challenges for password accounts, separate from sign-up codes."""
import hmac
import secrets
import time

from fastapi import BackgroundTasks, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import mail
from .auth import hash_password
from .inbox import _digest, confirm_inbox, is_gmail
from .models import AuditLog, GmailVerification, LoginSession, PasswordReset, User
from .realtime import manager
from .utils import RateLimiter, write_audit

DEMO_EMAIL = "demo@fintract.app"
_requests = RateLimiter(12, 3600)
_by_mailbox = RateLimiter(5, 3600)
_checks = RateLimiter(30, 3600)
_INVALID = "This code is incorrect or has expired. Check your email or request a new code."


class RecoverEmail(BaseModel):
    email: EmailStr


class ResetPassword(RecoverEmail):
    code: str = Field(pattern=r"^[0-9]{6}$")
    new_password: str = Field(min_length=10, max_length=72)


def find_user(db: Session, email: str) -> User | None:
    if is_gmail(email):
        # Older password registrations may have preserved a capitalized local part.
        matches = db.query(User).filter(func.lower(User.email) == email.lower()).limit(2).all()
        if len(matches) > 1:
            raise HTTPException(409, "Multiple accounts match this email. Contact support.")
        return matches[0] if matches else None
    return db.query(User).filter(User.email == email).first()


def throttle_request(email: str, ip: str) -> bool:
    mailbox = email.lower()
    if is_gmail(mailbox):
        mailbox = mailbox.split("@")[0].split("+")[0].replace(".", "")
    return _requests.allow(ip) and _by_mailbox.allow(_digest("recover:" + mailbox))


def _eligible_user(db: Session, email: str) -> User | None:
    if email.casefold() == DEMO_EMAIL:
        return None
    try:
        user = find_user(db, email)
    except HTTPException:  # Ambiguous legacy Gmail address
        return None
    if not user:
        return None
    db.refresh(user, with_for_update=True)
    if not user.is_active:
        return None
    # Google registrations have a random placeholder password. Do not add another
    # sign-in method to these identities via the recovery flow.
    if db.query(AuditLog.id).filter_by(user_id=user.id, action="user.register.google").first():
        return None
    return user


def _code_digest(user: User, sent_at: int, code: str) -> str:
    return _digest(f"reset:{user.id}:{user.hashed_password}:{sent_at}:{code}")


def issue_code(bind, email: str) -> None:
    # Own the session because this job runs after the HTTP response.
    with Session(bind) as db:
        user = _eligible_user(db, email)
        if not user:
            return
        uid, recipient = user.id, user.email
        row = db.get(PasswordReset, uid, with_for_update=True)
        now = int(time.time())
        if row and now - row.sent_at < 60:
            return
        if not row:
            row = PasswordReset(user_id=uid)
            db.add(row)
        code = f"{secrets.randbelow(1_000_000):06d}"
        digest = _code_digest(user, now, code)
        row.code_digest, row.sent_at, row.attempts_left = digest, now, 5
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return
        if not mail.send_reset_code(recipient, code):
            db.query(PasswordReset).filter_by(user_id=uid, code_digest=digest).delete()
            db.commit()


def reset_credentials(db: Session, payload: ResetPassword, ip: str, tasks: BackgroundTasks) -> None:
    if len(payload.new_password.encode()) > 72:
        raise HTTPException(400, "Choose a shorter password, up to 72 bytes.")
    if not _checks.allow(ip):
        raise HTTPException(429, "Too many attempts. Please try again later.")
    user = _eligible_user(db, payload.email)
    row = db.get(PasswordReset, user.id, with_for_update=True) if user else None
    now = int(time.time())
    if not row or not 0 <= now - row.sent_at < 600 or row.attempts_left <= 0:
        raise HTTPException(400, _INVALID)
    challenge = db.query(PasswordReset).filter_by(user_id=user.id, code_digest=row.code_digest).filter(
        PasswordReset.attempts_left > 0)
    if not hmac.compare_digest(row.code_digest, _code_digest(user, row.sent_at, payload.code)):
        challenge.update({"attempts_left": PasswordReset.attempts_left - 1}, synchronize_session=False)
        db.commit()
        raise HTTPException(400, _INVALID)
    if challenge.delete(synchronize_session=False) != 1:
        raise HTTPException(400, _INVALID)

    user.hashed_password = hash_password(payload.new_password)
    user.is_verified = True
    user.verification_token = None
    if is_gmail(user.email):
        mailbox = _digest("mailbox:" + user.email.lower())
        proof = db.get(GmailVerification, mailbox, with_for_update=True)
        if not proof:
            proof = GmailVerification(mailbox=mailbox, sent_at=now)
            db.add(proof)
        confirm_inbox(proof, user)
    sessions = db.query(LoginSession).filter_by(user_id=user.id, revoked_at=None).filter(
        LoginSession.expires_at > now)
    ids = [entry.id for entry in sessions.all()]
    if ids:
        sessions.filter(LoginSession.id.in_(ids)).update({"revoked_at": now}, synchronize_session=False)
    uid, email = user.id, user.email
    write_audit(db, "user.password.reset", user_id=uid, ip=ip)
    tasks.add_task(manager.close_sessions, uid, ids)
    tasks.add_task(mail.send_password_changed, email)
