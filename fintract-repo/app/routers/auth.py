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
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import create_access_token, get_current_user, hash_password, verify_password
from ..config import settings
from ..database import get_db
from ..inbox import check_inbox, confirm_inbox, is_gmail
from ..mail import send_login_alert
from ..models import User
from ..schemas import Token, UserCreate, UserOut, UserUpdate
from ..utils import write_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])

_DEMO_EMAIL = "demo@fintract.app"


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
    if email.casefold() == _DEMO_EMAIL:
        raise HTTPException(403, "Please use the demo button for the demo account.")
    # Exchange retries for the same Google sign-in share a Brevo idempotency key.
    event_id = uuid5(NAMESPACE_URL, f"fintract/{project}/{subject}/{authenticated}")
    return email, str(event_id)


def _find_user(db: Session, email: str) -> User | None:
    if is_gmail(email):
        # Older password registrations may have preserved a capitalized local part.
        matches = db.query(User).filter(func.lower(User.email) == email.lower()).limit(2).all()
        if len(matches) > 1:
            raise HTTPException(409, "Multiple accounts match this email. Contact support.")
        return matches[0] if matches else None
    return db.query(User).filter(User.email == email).first()


def _session(user: User, tasks: BackgroundTasks, *, recipient: str = "", google_event: str = "") -> Token:
    result = Token(access_token=create_access_token(str(user.id)), user=UserOut.model_validate(user))
    if recipient:
        tasks.add_task(send_login_alert, recipient, bool(google_event), datetime.now(timezone.utc),
                       google_event or secrets.token_hex(16))
    return result


@router.post("/google", response_model=Token)
def google_auth(payload: GoogleAuthRequest, request: Request, tasks: BackgroundTasks,
                db: Session = Depends(get_db)):
    claims = _verify_firebase_token(payload.id_token)
    email, event_id = _google_identity(claims)
    user = _find_user(db, email)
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
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Please sign in again.") from None
        db.refresh(user)
        write_audit(db, "user.register.google", user_id=user.id, ip=_client_ip(request))
    else:
        if not user.is_active:
            raise HTTPException(403, "This account is inactive.")
        user.is_verified = True
        user.verification_token = None
        write_audit(db, "user.login.google", user_id=user.id, ip=_client_ip(request))

    return _session(user, tasks, recipient=email, google_event=event_id)


# ─── Register ────────────────────────────────────────────────────────────────

@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    existing = _find_user(db, payload.email)
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    proof = check_inbox(db, payload.email, None, payload.verification_code, _client_ip(request))
    if isinstance(proof, JSONResponse):
        return proof
    is_demo = payload.email.lower() == _DEMO_EMAIL

    user = User(
        email=payload.email.lower() if is_gmail(payload.email) else payload.email,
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
        write_audit(db, "user.register.demo", user_id=user.id, ip=_client_ip(request))
    else:
        write_audit(db, "user.register", user_id=user.id, ip=_client_ip(request))

    return _session(user, tasks, recipient=user.email if is_gmail(user.email) else "")


# ─── Login ───────────────────────────────────────────────────────────────────

@router.post("/login", response_model=Token)
def login(request: Request, tasks: BackgroundTasks, form: OAuth2PasswordRequestForm = Depends(),
          verification_code: str | None = Form(default=None, pattern=r"^[0-9]{6}$"),
          db: Session = Depends(get_db)):
    user = _find_user(db, form.username)

    if not user or not verify_password(form.password, user.hashed_password):
        write_audit(db, "user.login_failed", ip=_client_ip(request), detail=form.username)
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    if not user.is_active:
        raise HTTPException(403, "This account is inactive.")
    proof = check_inbox(db, user.email, user.id, verification_code, _client_ip(request))
    if isinstance(proof, JSONResponse):
        return proof
    confirm_inbox(proof, user)
    write_audit(db, "user.login", user_id=user.id, ip=_client_ip(request))
    return _session(user, tasks, recipient=user.email if is_gmail(user.email) else "")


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
