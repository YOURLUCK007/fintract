"""Authentication: password hashing, JWT creation/verification, current-user dependency."""
import secrets
import time

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session, joinedload

from .config import settings
from .database import get_db
from .models import LoginSession, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def _device_name(agent: str) -> str:
    # Keep a coarse label only. Never render a user-supplied browser string.
    agent = agent[:1024].lower()
    browsers = (("edg", "Edge"), ("opr/", "Opera"), ("samsungbrowser", "Samsung Internet"),
                ("firefox", "Firefox"), ("fxios", "Firefox"), ("crios", "Chrome"),
                ("chrome", "Chrome"), ("safari", "Safari"))
    systems = (("iphone", "iPhone"), ("ipad", "iPad"), ("android", "Android"),
               ("windows", "Windows"), ("cros", "ChromeOS"), ("macintosh", "macOS"), ("linux", "Linux"))
    browser = next((label for key, label in browsers if key in agent), "Browser")
    system = next((label for key, label in systems if key in agent), None)
    return f"{browser} on {system}" if system else browser


def start_session(db: Session, user: User, method: str, agent: str) -> str:
    now = int(time.time())
    login = LoginSession(id=secrets.token_urlsafe(24), user_id=user.id, device=_device_name(agent),
                         method=method, signed_in_at=now,
                         expires_at=now + settings.access_token_expire_minutes * 60)
    db.add(login)
    # Keep recent sign-ins for 90 days, without removing any valid session.
    db.query(LoginSession).filter(LoginSession.user_id == user.id,
                                  LoginSession.expires_at < now - 90 * 86400).delete(
                                      synchronize_session=False)
    payload = {"sub": str(user.id), "sid": login.id, "exp": login.expires_at}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def resolve_session(db: Session, token: str | None) -> LoginSession | None:
    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm],
                             options={"require_exp": True, "require_sub": True})
        user_id, sid = int(payload["sub"]), payload["sid"]
        if not isinstance(sid, str) or len(sid) != 32:
            return None
    except (JWTError, KeyError, TypeError, ValueError, OverflowError):
        return None
    login = db.query(LoginSession).options(joinedload(LoginSession.user)).filter_by(
        id=sid, user_id=user_id, revoked_at=None).filter(LoginSession.expires_at > int(time.time())).first()
    if login and login.user and login.user.is_active:
        return login
    return None


def current_session(token: str | None = Depends(oauth2_scheme),
                    db: Session = Depends(get_db)) -> LoginSession:
    login = resolve_session(db, token)
    if not login:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in again.",
                            headers={"WWW-Authenticate": "Bearer"})
    return login


def get_current_user(login: LoginSession = Depends(current_session)) -> User:
    return login.user
