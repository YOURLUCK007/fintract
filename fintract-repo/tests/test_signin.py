"""Auth integration tests with an isolated database and no live email or Google requests."""
import re
import time
from unittest.mock import Mock

import dns.exception
import dns.resolver
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import inbox, mail, realtime, recovery
from app.auth import hash_password
from app.inbox import check_mail_domain
from app.config import Settings, settings
from app.database import Base, get_db
from app.models import AuditLog, InboxVerification, LoginSession, PasswordReset, User
from app.routers import auth, ws
from app.utils import RateLimiter


@pytest.fixture
def service(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)
    api = FastAPI()
    api.include_router(auth.router)
    api.include_router(ws.router)
    monkeypatch.setattr(realtime, "SessionLocal", sessions)
    monkeypatch.setattr(recovery, "_requests", RateLimiter(12, 3600))
    monkeypatch.setattr(recovery, "_by_mailbox", RateLimiter(5, 3600))
    monkeypatch.setattr(recovery, "_checks", RateLimiter(30, 3600))

    def database():
        with sessions() as db:
            yield db

    api.dependency_overrides[get_db] = database
    monkeypatch.setattr(inbox, "check_mail_domain", Mock())
    monkeypatch.setattr(inbox, "_sends", RateLimiter(8, 3600))
    monkeypatch.setattr(inbox, "_per_inbox", RateLimiter(5, 3600))
    monkeypatch.setattr(settings, "brevo_from_email", "sender@example.com")
    monkeypatch.setattr(settings, "brevo_api_key", "test-key")
    sender = Mock(return_value=httpx.Response(201, json={"messageId": "fake"}))
    monkeypatch.setattr(mail.httpx, "post", sender)
    claims = {
        "sub": "google-test", "email": "member@gmail.com", "email_verified": True,
        "firebase": {"sign_in_provider": "google.com"}, "auth_time": int(time.time()),
        "aud": settings.firebase_project_id,
        "iss": "https://securetoken.google.com/" + settings.firebase_project_id,
    }
    monkeypatch.setattr(auth.google_id_token, "verify_firebase_token", Mock(return_value=claims))
    with TestClient(api) as client:
        yield client, sessions, sender, claims
    engine.dispose()


def google(client):
    return client.post("/api/auth/google", json={"id_token": "test", "email": "other@example.com"})


def code_from(sender):
    body = sender.call_args.kwargs["json"]["textContent"]
    return re.search(r"\b[0-9]{6}\b", body)[0]


def test_google_new_returning_and_session_restore(service):
    client, sessions, sender, claims = service
    first = google(client)
    assert first.status_code == 200
    assert auth.google_id_token.verify_firebase_token.call_args.kwargs["audience"] == settings.firebase_project_id
    headers = {"Authorization": "Bearer " + first.json()["access_token"]}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert sender.call_count == 1
    body = sender.call_args.kwargs["json"]
    assert body["to"] == [{"email": "member@gmail.com"}]
    assert "signed in to FinTract" in body["htmlContent"]
    assert "IST" in body["textContent"] and "Google" in body["textContent"]
    assert first.json()["access_token"] not in str(body)
    assert "test-key" not in str(client.get("/api/auth/firebase-config").json())
    assert google(client).json()["user"]["id"] == first.json()["user"]["id"]
    assert sender.call_args.kwargs["json"]["headers"] == body["headers"]
    claims["auth_time"] += 1
    assert google(client).status_code == 200
    assert sender.call_args.kwargs["json"]["headers"] != body["headers"]
    with sessions() as db:
        assert db.query(User).count() == 1


@pytest.mark.parametrize("bad", [
    {"email_verified": False}, {"email_verified": "false"}, {"email_verified": None},
    {"email": ""}, {"email": "missing"}, {"email": "demo@fintract.app"},
    {"firebase": {"sign_in_provider": "password"}}, {"firebase": {}}, {"iss": "other"},
    {"aud": "other"}, {"sub": ""}, {"auth_time": 1},
])
def test_unverified_identity_cannot_login_or_send(service, bad):
    client, sessions, sender, claims = service
    claims.update(bad)
    assert google(client).status_code in (401, 403)
    with sessions() as db:
        assert not db.query(User).count()
    sender.assert_not_called()


def test_bad_token_and_disabled_account(service):
    client, sessions, sender, claims = service
    verifier = auth.google_id_token.verify_firebase_token
    verifier.side_effect = ValueError("sensitive error")
    r = google(client)
    assert r.status_code == 401 and "sensitive error" not in r.text
    verifier.side_effect = None
    with sessions() as db:
        db.add(User(email=claims["email"], is_active=False, hashed_password=hash_password("example1")))
        db.commit()
    assert google(client).status_code == 403
    assert client.post("/api/auth/login", data={"username": claims["email"], "password": "example1"}).status_code == 403
    sender.assert_not_called()


def test_gmail_signup_and_future_password_login(service):
    client, sessions, sender, claims = service
    registration = {"email": "Member@GMAIL.COM", "password": "example1"}
    r = client.post("/api/auth/register", json=registration)
    assert r.status_code == 202 and r.json()["verification_required"] and "access_token" not in r.json()
    code = code_from(sender)
    with sessions() as db:
        assert db.query(User).count() == 0
        assert db.query(InboxVerification).one().code_digest != code
    assert client.post("/api/auth/register", json=registration).status_code == 202
    assert sender.call_count == 1
    wrong = f"{(int(code) + 1) % 1000000:06d}"
    assert client.post("/api/auth/register", json={**registration, "verification_code": wrong}).status_code == 400
    r = client.post("/api/auth/register", json={**registration, "verification_code": code})
    assert r.status_code == 201 and r.json()["access_token"]
    assert sender.call_count == 2 and "sign-in" in sender.call_args.kwargs["json"]["subject"]
    with sessions() as db:
        assert db.query(InboxVerification).one().code_digest is None
    login = {"username": claims["email"], "password": "example1"}
    assert client.post("/api/auth/login", data=login).status_code == 200
    assert sender.call_count == 3
    assert google(client).json()["user"]["id"] == r.json()["user"]["id"]
    assert client.post("/api/auth/login", data={**login, "password": "wrong"}).status_code == 401
    assert sender.call_count == 4


def test_old_gmail_account_must_prove_ownership_once(service):
    client, sessions, sender, claims = service
    with sessions() as db:
        db.add(User(email=claims["email"], is_verified=True, hashed_password=hash_password("example1")))
        db.commit()
    form = {"username": claims["email"], "password": "example1"}
    assert client.post("/api/auth/login", data=form).status_code == 202
    code = code_from(sender)
    assert client.post("/api/auth/login", data={**form, "verification_code": code}).status_code == 200
    assert client.post("/api/auth/login", data=form).status_code == 200
    assert sender.call_count == 3


@pytest.mark.parametrize("expire", [False, True])
def test_expired_or_exhausted_code(service, expire):
    client, sessions, sender, _ = service
    body = {"email": "test@gmail.com", "password": "example1"}
    client.post("/api/auth/register", json=body)
    code = code_from(sender)
    if expire:
        with sessions() as db:
            db.query(InboxVerification).one().sent_at -= 601
            db.commit()
    else:
        wrong = f"{(int(code) + 1) % 1000000:06d}"
        for _ in range(5):
            assert client.post("/api/auth/register", json={**body, "verification_code": wrong}).status_code == 400
    assert client.post("/api/auth/register", json={**body, "verification_code": code}).status_code == 400
    assert sender.call_count == 1


def test_delivery_failure_blocks_only_unverified_password_user(service):
    client, sessions, sender, _ = service
    sender.side_effect = httpx.ReadTimeout("unavailable")
    body = {"email": "test@gmail.com", "password": "example1"}
    assert client.post("/api/auth/register", json=body).status_code == 503
    assert google(client).status_code == 200
    with sessions() as db:
        assert db.query(User).count() == 1


@pytest.mark.parametrize("address", ["Person@outlook.com", "tester@yahoo.com", "student@college.edu"])
def test_all_password_providers_require_inbox_proof(service, address):
    client, sessions, sender, _ = service
    body = {"email": address, "password": "example1"}
    response = client.post("/api/auth/register", json=body)
    assert response.status_code == 202 and "access_token" not in response.json()
    assert sender.call_args.kwargs["json"]["to"] == [{"email": address}]
    inbox.check_mail_domain.assert_called_once_with(address)
    with sessions() as db:
        assert db.query(User).count() == db.query(LoginSession).count() == 0
    code = code_from(sender)
    done = client.post("/api/auth/register", json={**body, "verification_code": code})
    assert done.status_code == 201 and done.json()["access_token"]
    # Re-registering must never overwrite a completed proof or issue a session.
    assert client.post("/api/auth/register", json=body).json() == response.json()
    assert client.post("/api/auth/register", json={**body, "verification_code": code}).status_code == 400
    assert login(client, address, "example1").status_code == 200
    assert sender.call_count == 1
    inbox.check_mail_domain.assert_called_once()


def test_old_non_gmail_user_requires_code_after_password_only(service):
    client, sessions, sender, _ = service
    address = "Student@college.edu"
    with sessions() as db:
        db.add(User(email=address, hashed_password=hash_password("first-password"), is_verified=True))
        db.commit()
    missing = login(client, "unknown@college.edu")
    wrong = login(client, address, "wrong-password")
    assert missing.status_code == wrong.status_code == 401
    assert missing.json() == wrong.json()
    sender.assert_not_called()
    inbox.check_mail_domain.assert_not_called()
    response = login(client, address)
    assert response.status_code == 202 and "access_token" not in response.json()
    form = {"username": address, "password": "first-password", "verification_code": code_from(sender)}
    with sessions() as db:
        assert db.query(LoginSession).count() == 0
    assert client.post("/api/auth/login", data=form).status_code == 200
    assert login(client, address).status_code == 200
    assert sender.call_count == 1


@pytest.mark.parametrize("address", ["no-address", "a@domain", "a@@example.org", "a..b@example.com"])
def test_invalid_input_never_sends_or_logs_in(service, address):
    client, _, sender, _ = service
    assert login(client, address).status_code == 400
    assert client.post("/api/auth/register", json={"email": address, "password": "example1"}).status_code == 422
    sender.assert_not_called()
    inbox.check_mail_domain.assert_not_called()


def test_domain_without_mail_rejected_before_delivery(service, monkeypatch):
    client, sessions, sender, _ = service
    monkeypatch.setattr(inbox, "check_mail_domain", check_mail_domain)
    monkeypatch.setattr(dns.resolver.Resolver, "resolve", Mock(side_effect=dns.resolver.NXDOMAIN))
    response = client.post("/api/auth/register", json={"email": "test@absent.example.org", "password": "example1"})
    assert response.status_code == 400 and "domain" in response.json()["detail"]
    sender.assert_not_called()
    with sessions() as db:
        assert db.query(User).count() == db.query(InboxVerification).count() == 0


def test_null_mx_blocks_mail_and_account_creation(service, monkeypatch):
    client, sessions, sender, _ = service
    monkeypatch.setattr(inbox, "check_mail_domain", check_mail_domain)
    # A domain can exist and explicitly decline mail with a null MX record.
    resolver = Mock(return_value=[Mock(preference=0, exchange=".")])
    monkeypatch.setattr(dns.resolver.Resolver, "resolve", resolver)
    response = client.post("/api/auth/register", json={"email": "test@example.org", "password": "example1"})
    assert response.status_code == 400 and "domain" in response.json()["detail"]
    sender.assert_not_called()
    with sessions() as db:
        assert db.query(User).count() == 0


def test_temporary_dns_timeout_still_requires_code(service, monkeypatch):
    client, sessions, sender, _ = service
    monkeypatch.setattr(inbox, "check_mail_domain", check_mail_domain)
    monkeypatch.setattr(dns.resolver.Resolver, "resolve", Mock(side_effect=dns.exception.Timeout))
    response = client.post("/api/auth/register", json={"email": "test@company.org", "password": "example1"})
    assert response.status_code == 202 and "access_token" not in response.json()
    assert sender.call_count == 1
    with sessions() as db:
        assert not db.query(User).count()


def test_code_cannot_create_another_address(service):
    client, sessions, sender, _ = service
    body = {"email": "A@school.edu", "password": "first-password"}
    assert client.post("/api/auth/register", json=body).status_code == 202
    code = code_from(sender)
    for address in ("a@school.edu", "A@other.edu"):
        attempt = {**body, "email": address, "verification_code": code}
        assert client.post("/api/auth/register", json=attempt).status_code == 400
    with sessions() as db:
        assert not db.query(User).count()
    assert client.post("/api/auth/register", json={**body, "verification_code": code}).status_code == 201


def test_reset_also_proves_non_google_mailbox(service):
    client, sessions, sender, _ = service
    with sessions() as db:
        db.add(User(email="person@example.com", hashed_password=hash_password("old-password")))
        db.commit()
    request_reset(client)
    assert finish_reset(client, code_from(sender)).status_code == 200
    sender.reset_mock()
    assert login(client, password="second-password").status_code == 200
    sender.assert_not_called()


def test_old_render_variable_and_canonical_name(monkeypatch):
    monkeypatch.delenv("BREVO_FROM_EMAIL", raising=False)
    monkeypatch.setenv("BREVO_FROM_EMAI", "legacy@example.com")
    assert Settings(_env_file=None).brevo_from_email == "legacy@example.com"
    monkeypatch.setenv("BREVO_FROM_EMAIL", "mail@example.com")
    assert Settings(_env_file=None).brevo_from_email == "mail@example.com"


def bearer(response):
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def signup(client, sender, email="person@example.com"):
    body = {"email": email, "password": "first-password"}
    assert client.post("/api/auth/register", json=body).status_code == 202
    result = client.post("/api/auth/register", json={**body, "verification_code": code_from(sender)})
    sender.reset_mock()
    return bearer(result)


def login(client, email="person@example.com", password="first-password"):
    return client.post("/api/auth/login", data={"username": email, "password": password},
                       headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/130 Edg/130"})


def request_reset(client, email="person@example.com"):
    return client.post("/api/auth/forgot-password", json={"email": email})


def finish_reset(client, code, email="person@example.com", password="second-password"):
    return client.post("/api/auth/reset-password",
                       json={"email": email, "code": code, "new_password": password})


def test_recovery_is_private_and_limited(service):
    client, sessions, sender, _ = service
    signup(client, sender)
    google(client)
    with sessions() as db:
        db.add(User(email="disabled@example.com", hashed_password="unused", is_active=False))
        db.commit()
    sender.reset_mock()
    expected = request_reset(client)
    assert expected.status_code == 202 and "access_token" not in expected.json()
    assert sender.call_args.kwargs["json"]["subject"] == "Reset your FinTract password"
    for address in ("person@example.com", "disabled@example.com", "unknown@example.com",
                    "demo@fintract.app", "member@gmail.com"):
        response = request_reset(client, address)
        assert response.status_code == 202 and response.json() == expected.json()
    assert sender.call_count == 1
    with sessions() as db:
        row = db.query(PasswordReset).one()
        assert len(row.code_digest) == 64 and row.attempts_left == 5


def test_reset_is_single_use_and_revokes_all_sessions(service):
    client, sessions, sender, _ = service
    first = signup(client, sender)
    second = bearer(login(client))
    unrelated = signup(client, sender, "elsewhere@example.com")
    request_reset(client)
    code = code_from(sender)
    assert finish_reset(client, code, "elsewhere@example.com").status_code == 400
    assert finish_reset(client, code, password="short").status_code == 422
    assert finish_reset(client, code, password="₹" * 25).status_code == 400
    assert client.get("/api/auth/me", headers=first).status_code == 200
    done = finish_reset(client, code)
    assert done.status_code == 200 and "access_token" not in done.json()
    assert sender.call_args.kwargs["json"]["subject"] == "Your FinTract password changed"
    assert "second-password" not in str(sender.call_args)
    assert finish_reset(client, code).status_code == 400
    assert all(client.get("/api/auth/me", headers=h).status_code == 401 for h in [first, second])
    assert client.get("/api/auth/me", headers=unrelated).status_code == 200
    assert login(client).status_code == 401
    assert login(client, password="second-password").status_code == 200
    with sessions() as db:
        assert not db.query(PasswordReset).count()


@pytest.mark.parametrize("reason", ["expired", "too many attempts", "delivery failure"])
def test_invalid_reset_keeps_password_and_sessions(service, reason):
    client, sessions, sender, _ = service
    current = signup(client, sender)
    if reason == "delivery failure":
        sender.return_value = httpx.Response(401)
    assert request_reset(client).status_code == 202
    code = code_from(sender)
    if reason == "expired":
        with sessions() as db:
            db.query(PasswordReset).one().sent_at -= 601
            db.commit()
    elif reason == "too many attempts":
        wrong = f"{(int(code) + 1) % 1000000:06d}"
        for _ in range(5):
            assert finish_reset(client, wrong).status_code == 400
    assert finish_reset(client, code).status_code == 400
    assert client.get("/api/auth/me", headers=current).status_code == 200
    assert login(client).status_code == 200


def test_gmail_recovery_proves_mailbox(service):
    client, sessions, sender, _ = service
    with sessions() as db:
        db.add(User(email="Person@gmail.com", hashed_password=hash_password("old-password")))
        db.commit()
    request_reset(client, "person@gmail.com")
    assert finish_reset(client, code_from(sender), "person@gmail.com").status_code == 200
    assert login(client, "person@gmail.com", "second-password").json().get("access_token")


def test_session_controls_preserve_other_accounts_and_close_sockets(service):
    client, sessions, sender, _ = service
    mine = signup(client, sender)
    second = bearer(login(client))
    foreign = signup(client, sender, "someone@example.com")
    endpoint = "/api/auth/sessions"
    assert client.get(endpoint).status_code == 401
    result = client.get(endpoint, headers=mine)
    assert result.headers["cache-control"] == "no-store"
    active = result.json()["active"]
    assert len(active) == 2
    target = next(item for item in active if not item["current"])
    assert target["device"] == "Edge on Windows" and target["method"] == "Password"
    assert "access_token" not in result.text and "hashed_password" not in result.text
    url = endpoint + "/" + target["id"]
    assert client.delete(url, headers=foreign).status_code == 404
    assert client.delete(url, headers=second).status_code == 404
    with client.websocket_connect("/ws") as sock:
        sock.send_text(second["Authorization"][7:])
        assert sock.receive_json()["type"] == "connected"
        assert client.delete(url, headers=mine).json()["signed_out"] == 1
        assert sock.receive()["code"] == 4401
    with client.websocket_connect("/ws") as sock:
        sock.send_text(second["Authorization"][7:])
        assert sock.receive()["code"] == 4401
    assert client.get(endpoint, headers=second).status_code == 401
    assert client.get(endpoint, headers=mine).json()["history"][0]["status"] == "Signed out"
    more = [bearer(login(client)), bearer(login(client))]
    assert client.delete(endpoint + "/others", headers=mine).json()["signed_out"] == 2
    assert all(client.get(endpoint, headers=h).status_code == 401 for h in more)
    assert client.get(endpoint, headers=foreign).status_code == 200
    assert client.post("/api/auth/logout", headers=mine).status_code == 200
    assert client.get(endpoint, headers=mine).status_code == 401


def test_demo_cannot_see_or_end_another_browser(service):
    client, sessions, _, _ = service
    address = "demo@fintract.app"
    with sessions() as db:
        db.add(User(email=address, hashed_password=hash_password("first-password")))
        db.commit()
    first, second = bearer(login(client, address)), bearer(login(client, address))
    result = client.get("/api/auth/sessions", headers=first).json()
    assert result["demo"] and len(result["active"]) == 1 and not result["history"]
    assert client.delete("/api/auth/sessions/others", headers=first).status_code == 403
    assert client.get("/api/auth/me", headers=second).status_code == 200


def test_session_expiry_and_google_history(service):
    client, sessions, _, _ = service
    first = bearer(google(client))
    with sessions() as db:
        db.query(LoginSession).one().expires_at = int(time.time()) - 1
        db.commit()
    assert client.get("/api/auth/me", headers=first).status_code == 401
    result = client.get("/api/auth/sessions", headers=bearer(google(client))).json()
    assert result["history"][0]["status"] == "Expired"
    assert result["active"][0]["method"] == "Google"


def test_only_own_successful_legacy_signins_appear_once(service):
    client, sessions, sender, _ = service
    me = signup(client, sender)
    other = signup(client, sender, "another@example.com")
    with sessions() as db:
        uid = db.query(User).filter_by(email="person@example.com").one().id
        db.add(AuditLog(user_id=uid, action="user.login.google", ip="192.0.2.1"))
        db.add(AuditLog(user_id=uid, action="user.login_failed"))
        db.commit()
    response = client.get("/api/auth/sessions", headers=me)
    history = response.json()["history"]
    assert len(history) == 1 and history[0]["method"] == "Google"
    assert history[0]["device"] == "Device not recorded" and "192.0.2.1" not in response.text
    assert not client.get("/api/auth/sessions", headers=other).json()["history"]


def test_resend_replaces_the_old_code_and_limits_sends(service, monkeypatch):
    client, sessions, sender, _ = service
    signup(client, sender)
    values = iter(range(110000, 110010))
    monkeypatch.setattr(recovery.secrets, "randbelow", lambda _: next(values))
    for _ in range(6):
        assert request_reset(client).status_code == 202
        with sessions() as db:
            row = db.query(PasswordReset).one()
            if sender.call_count < 5:
                row.sent_at -= 61
                db.commit()
    assert sender.call_count == 5
    assert finish_reset(client, "110000").status_code == 400
    assert finish_reset(client, code_from(sender)).status_code == 200
