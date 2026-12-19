"""Auth integration tests with an isolated database and no live email or Google requests."""
import re
import time
from unittest.mock import Mock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import inbox, mail
from app.auth import hash_password
from app.config import Settings, settings
from app.database import Base, get_db
from app.models import GmailVerification, User
from app.routers import auth
from app.utils import RateLimiter


@pytest.fixture
def service(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)
    api = FastAPI()
    api.include_router(auth.router)

    def database():
        with sessions() as db:
            yield db

    api.dependency_overrides[get_db] = database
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
        assert db.query(GmailVerification).one().code_digest != code
    assert client.post("/api/auth/register", json=registration).status_code == 202
    assert sender.call_count == 1
    wrong = f"{(int(code) + 1) % 1000000:06d}"
    assert client.post("/api/auth/register", json={**registration, "verification_code": wrong}).status_code == 400
    r = client.post("/api/auth/register", json={**registration, "verification_code": code})
    assert r.status_code == 201 and r.json()["access_token"]
    assert sender.call_count == 2 and "sign-in" in sender.call_args.kwargs["json"]["subject"]
    with sessions() as db:
        assert db.query(GmailVerification).one().code_digest is None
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
            db.query(GmailVerification).one().sent_at -= 601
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


def test_non_gmail_password_no_mail(service):
    client, _, sender, _ = service
    body = {"email": "tester@example.com", "password": "example1"}
    assert client.post("/api/auth/register", json=body).status_code == 201
    assert client.post("/api/auth/login", data={"username": body["email"], "password": body["password"]}).status_code == 200
    sender.assert_not_called()


def test_old_render_variable_and_canonical_name(monkeypatch):
    monkeypatch.delenv("BREVO_FROM_EMAIL", raising=False)
    monkeypatch.setenv("BREVO_FROM_EMAI", "legacy@example.com")
    assert Settings(_env_file=None).brevo_from_email == "legacy@example.com"
    monkeypatch.setenv("BREVO_FROM_EMAIL", "mail@example.com")
    assert Settings(_env_file=None).brevo_from_email == "mail@example.com"
