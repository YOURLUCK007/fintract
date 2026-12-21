"""Authentication endpoints: register, login, Google OAuth, profile."""
import secrets
import time
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

import google.auth.exceptions
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import current_session, get_current_user, hash_password, start_session, verify_password
from ..config import settings
from ..database import get_db
from ..inbox import (DEMO_EMAIL, account_address, check_inbox, confirm_inbox, is_gmail,
                     pending_verification, typed_address)
from ..mail import send_login_alert
from ..models import AuditLog, LoginSession, User
from ..realtime import manager
from ..recovery import (RecoverEmail, ResetPassword, find_user, issue_code,
                        reset_credentials, throttle_request)
from ..schemas import Token, UserCreate, UserOut, UserUpdate
from ..utils import write_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])
# Also check a password hash for unknown addresses so the response does not
# disclose which email addresses have an account through a fast failure.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _verify_firebase_token(id_token: str) -> dict:
    """Verify a Firebase ID token using Google's public keys. No service account needed."""
    try:
        request = google_requests.Request()
        return google_id_token.verify_firebase_token(
            id_token, request, audience=settings.firebase_project_id
        )
    except google.auth.exceptions.TransportError:
        raise HTTPException(503, "Google verification is unavailable. Please try again.") from None
    except (google.auth.exceptions.GoogleAuthError, ValueError, TypeError, KeyError):
        raise HTTPException(401, "Google sign-in failed. Please sign in again.") from None


# Firebase web configuration. Server-only credentials never leave the app.

@router.get("/firebase-config")
def firebase_config():
    return {
        "apiKey": settings.google_api_key,
        "authDomain": settings.firebase_auth_domain,
        "projectId": settings.firebase_project_id,
        "storageBucket": settings.firebase_storage_bucket,
        "messagingSenderId": settings.firebase_messaging_sender_id,
        "appId": settings.firebase_app_id,
    }


# ─── Google sign-in ──────────────────────────────────────────────────────────

class GoogleAuthRequest(BaseModel):
    id_token: str = Field(min_length=1, max_length=16384)


def _google_identity(claims: dict) -> tuple[str, str]:
    """Use only Firebase-signed claims, never a client-supplied email address."""
    project = settings.firebase_project_id
    provider = claims.get("firebase")
    subject = claims.get("sub")
    authenticated = claims.get("auth_time")
    if (
        not project or claims.get("aud") != project
        or claims.get("iss") != f"https://securetoken.google.com/{project}"
        or not isinstance(subject, str) or not 1 <= len(subject) <= 128
        or not isinstance(provider, dict) or provider.get("sign_in_provider") != "google.com"
    ):
        raise HTTPException(401, "Use Continue with Google to sign in.")
    if type(authenticated) is not int or not -30 <= time.time() - authenticated <= 600:
        raise HTTPException(401, "Google sign-in expired. Please sign in again.")
    email = claims.get("email")
    if claims.get("email_verified") is not True or not isinstance(email, str):
        raise HTTPException(403, "Please sign in with a verified Google email address.")
    try:
        email = validate_email(email, check_deliverability=False).normalized
    except EmailNotValidError:
        raise HTTPException(403, "Google did not provide a valid email address.") from None
    if email.casefold() == DEMO_EMAIL:
        raise HTTPException(403, "Please use the demo button for the demo account.")
    # Exchange retries for the same Google sign-in share a Brevo idempotency key.
    event_id = uuid5(NAMESPACE_URL, f"fintract/{project}/{subject}/{authenticated}")
    return email, str(event_id)


def _session(db: Session, user: User, request: Request, tasks: BackgroundTasks, action: str,
             *, recipient: str = "", google_event: str = "") -> Token:
    method = "Google" if google_event else "Password"
    token = start_session(db, user, method, request.headers.get("user-agent", ""))
    result = Token(access_token=token, user=UserOut.model_validate(user))
    # Save the session and audit event in the same transaction.
    write_audit(db, action, user_id=user.id, ip=_client_ip(request), detail="session")
    if recipient:
        tasks.add_task(send_login_alert, recipient, bool(google_event), datetime.now(timezone.utc),
                       google_event or secrets.token_hex(16))
    return result


@router.post("/google", response_model=Token)
def google_auth(payload: GoogleAuthRequest, request: Request, tasks: BackgroundTasks,
                db: Session = Depends(get_db)):
    claims = _verify_firebase_token(payload.id_token)
    email, event_id = _google_identity(claims)
    user = find_user(db, email)
    if not user:
        name = str(claims.get("name") or email.split("@")[0].title())
        user = User(
            email=email.lower() if is_gmail(email) else email,
            full_name=name[:255],
            hashed_password=hash_password(secrets.token_urlsafe(32)),
            is_verified=True,
        )
        db.add(user)
        try:
            # Commit the Google identity and its provider audit record together.
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Please sign in again.") from None
        db.refresh(user)
        action = "user.register.google"
    else:
        if not user.is_active:
            raise HTTPException(403, "This account is inactive.")
        user.is_verified = True
        user.verification_token = None
        action = "user.login.google"

    return _session(db, user, request, tasks, action, recipient=email, google_event=event_id)


# ─── Register ────────────────────────────────────────────────────────────────

@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    address = account_address(payload.email)
    is_demo = address == DEMO_EMAIL
    if find_user(db, address):
        if is_demo:
            raise HTTPException(400, "Use the demo button to sign in.")
        if payload.verification_code:
            raise HTTPException(400, "That code is no longer valid. Request a new code.")
        # Do not replace an existing user's proof or expose registration status.
        return pending_verification()

    proof = check_inbox(db, address, None, payload.verification_code, _client_ip(request))
    if isinstance(proof, JSONResponse):
        return proof

    user = User(
        email=address,
        full_name=payload.full_name or payload.email.split("@")[0].title(),
        hashed_password=hash_password(payload.password),
        monthly_income=payload.monthly_income,
        risk_tolerance=payload.risk_tolerance,
        is_verified=True,
        verification_token=None,
    )
    db.add(user)
    try:
        db.flush()
        confirm_inbox(proof, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Please log in with your existing account.") from None
    db.refresh(user)

    if is_demo:
        from ..seed import seed_user_demo_data
        seed_user_demo_data(db, user)
        action = "user.register.demo"
    else:
        action = "user.register"

    return _session(db, user, request, tasks, action, recipient=user.email if is_gmail(user.email) else "")


# ─── Login ───────────────────────────────────────────────────────────────────

@router.post("/login", response_model=Token)
def login(request: Request, tasks: BackgroundTasks, form: OAuth2PasswordRequestForm = Depends(),
          verification_code: str | None = Form(default=None, pattern=r"^[0-9]{6}$"),
          db: Session = Depends(get_db)):
    address = account_address(typed_address(form.username))
    user = find_user(db, address)
    original_hash = user.hashed_password if user else _DUMMY_HASH
    if not verify_password(form.password, original_hash) or not user:
        write_audit(db, "user.login_failed", ip=_client_ip(request))
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    if not user.is_active:
        raise HTTPException(403, "This account is inactive.")
    # Serialize session creation with recovery so an old password cannot reopen a session.
    db.refresh(user, with_for_update=True)
    if not user.is_active or user.hashed_password != original_hash:
        raise HTTPException(401, "Please sign in again.")
    proof = check_inbox(db, user.email, user.id, verification_code, _client_ip(request))
    if isinstance(proof, JSONResponse):
        return proof
    confirm_inbox(proof, user)
    action = "user.login"
    return _session(db, user, request, tasks, action, recipient=user.email if is_gmail(user.email) else "")


@router.post("/forgot-password", status_code=202)
def forgot_password(payload: RecoverEmail, request: Request, tasks: BackgroundTasks,
                    db: Session = Depends(get_db)):
    # Account lookup and email delivery happen after sending the same reply to everyone.
    if throttle_request(payload.email, _client_ip(request)):
        tasks.add_task(issue_code, db.get_bind(), payload.email)
    return {"message": "If you have a password account, check your email for a reset code."}


@router.post("/reset-password")
def reset_password(payload: ResetPassword, request: Request, tasks: BackgroundTasks,
                   db: Session = Depends(get_db)):
    reset_credentials(db, payload, _client_ip(request), tasks)
    return {"message": "Password updated. Sign in again on each device."}


@router.get("/sessions")
def sessions(login: LoginSession = Depends(current_session), db: Session = Depends(get_db)):
    now = int(time.time())
    demo = login.user.email.casefold() == DEMO_EMAIL
    rows = db.query(LoginSession).filter_by(user_id=login.user_id)
    if demo:
        rows = rows.filter_by(id=login.id)
    rows = rows.order_by(LoginSession.signed_in_at.desc(), LoginSession.id.desc())

    def summary(row):
        return {"id": row.id, "current": row.id == login.id, "method": row.method,
                "device": row.device, "signed_in_at": row.signed_in_at,
                "status": "Signed out" if row.revoked_at else "Expired" if row.expires_at <= now else "Active"}

    active = rows.filter(LoginSession.revoked_at.is_(None), LoginSession.expires_at > now).all()
    ended = rows.filter((LoginSession.revoked_at.is_not(None)) | (LoginSession.expires_at <= now))
    history = [summary(r) for r in ended.limit(20)]
    if not demo and len(history) < 20:
        # Pre-session versions recorded successful logins without a browser label.
        cutoff = datetime.fromtimestamp(now - 90 * 86400, timezone.utc).replace(tzinfo=None)
        earlier = db.query(AuditLog.action, AuditLog.created_at).filter(
            AuditLog.user_id == login.user_id, AuditLog.detail == "", AuditLog.created_at >= cutoff,
            AuditLog.action.in_(("user.login", "user.register", "user.login.google", "user.register.google")),
        ).order_by(AuditLog.created_at.desc()).limit(20 - len(history))
        for action, stamp in earlier:
            history.append({"device": "Device not recorded", "status": "Signed out",
                            "method": "Google" if action.endswith(".google") else "Password",
                            "signed_in_at": int(stamp.replace(tzinfo=timezone.utc).timestamp())})
    return JSONResponse({"demo": demo, "active": [summary(r) for r in active],
                         "history": history}, headers={"Cache-Control": "no-store"})


@router.delete("/sessions/{session_id}")
def sign_out_devices(session_id: str, tasks: BackgroundTasks, login: LoginSession = Depends(current_session),
                     db: Session = Depends(get_db)):
    if login.user.email.casefold() == DEMO_EMAIL:
        raise HTTPException(403, "Other demo sessions are private.")
    now = int(time.time())
    query = db.query(LoginSession).filter_by(user_id=login.user_id, revoked_at=None).filter(
        LoginSession.id != login.id, LoginSession.expires_at > now)
    if session_id != "others":
        query = query.filter_by(id=session_id)
    targets = [row.id for row in query.with_for_update().all()]
    if not targets and session_id != "others":
        raise HTTPException(404, "Device session not found.")
    if targets:
        query.filter(LoginSession.id.in_(targets)).update({"revoked_at": now}, synchronize_session=False)
        write_audit(db, "user.signout.remote", user_id=login.user_id)
        tasks.add_task(manager.close_sessions, login.user_id, targets)
    return {"signed_out": len(targets)}


@router.post("/logout")
def logout(tasks: BackgroundTasks, login: LoginSession = Depends(current_session), db: Session = Depends(get_db)):
    login.revoked_at = int(time.time())
    write_audit(db, "user.logout", user_id=login.user_id)
    tasks.add_task(manager.close_sessions, login.user_id, [login.id])
    return {"signed_out": 1}


# ─── Profile ─────────────────────────────────────────────────────────────────

@router.get("/me", response_model=UserOut)
def me(current: User = Depends(get_current_user)):
    return current


@router.patch("/me", response_model=UserOut)
def update_me(payload: UserUpdate, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(current, field, value)
    db.commit()
    db.refresh(current)
    return current
