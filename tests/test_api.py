import asyncio
from contextlib import ExitStack
from datetime import UTC, date, datetime, timedelta
import os
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.db import Base
from app.main import ApiRequestBodyLimit, create_app
from app.models import CollectionAccount, Job, PayCycle, SplitRule, User, Wallet

SUPABASE_URL = "https://fixture-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"


@pytest.fixture
def signing_key(monkeypatch):
    key = ec.generate_private_key(ec.SECP256R1())
    jwk = jwt.algorithms.ECAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk.update(kid="fixture", use="sig", alg="ES256")

    def jwks(url, timeout):
        assert url == f"{ISSUER}/.well-known/jwks.json"
        return httpx.Response(200, json={"keys": [jwk]}, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.auth.httpx.get", jwks)
    return key


@pytest.fixture
def client(signing_key):
    app = create_app(Settings(
        database_url="sqlite+pysqlite:///:memory:", supabase_url=SUPABASE_URL, cors_origins=""
    ))
    Base.metadata.create_all(app.state.db.engine)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def headers(signing_key):
    def sign(**overrides):
        now = datetime.now(UTC)
        claims = {
            "sub": str(uuid4()),
            "session_id": str(uuid4()),
            "iss": ISSUER,
            "aud": "authenticated",
            "role": "authenticated",
            "iat": now - timedelta(seconds=5),
            "exp": now + timedelta(minutes=10),
            **overrides,
        }
        token = jwt.encode(claims, signing_key, "ES256", headers={"kid": "fixture"})
        return {"Authorization": f"Bearer {token}"}

    return sign


def test_health_readiness_and_openapi(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ready"}
    schema = client.get("/openapi.json").json()
    assert schema["paths"]["/api/v1/me"]["get"]["security"] == [{"HTTPBearer": []}]
    assert schema["paths"]["/api/v1/split-executions"]["post"]["security"] == [{"HTTPBearer": []}]
    assert schema["paths"]["/api/v1/webhooks/{provider_name}"]["post"].get("security") is None
    assert "/api/v1/internal/dispatch" not in schema["paths"]
    with TestClient(create_app(Settings(database_url="", supabase_url="", cors_origins=""))) as no_db:
        index = no_db.get("/")
        assert index.status_code == 200
        assert index.headers["content-type"].startswith("text/html")
        assert "<h1>PaySplit API</h1>" in index.text
        for path in ("/docs", "/health", "/ready"):
            assert f'href="{path}"' in index.text
        assert "text/html" in schema["paths"]["/"]["get"]["responses"]["200"]["content"]
        assert no_db.get("/health").status_code == 200
        assert no_db.get("/ready").status_code == 503


def test_mutation_body_limit_rejects_before_validation(client, headers):
    result = client.post("/api/v1/wallets", headers=headers(), json={"name": " " * ApiRequestBodyLimit.limit})
    assert result.status_code == 413
    assert result.json() == {"detail": "Request body too large"}


def test_mutation_body_limit_counts_stream_chunks_without_content_length():
    limit = ApiRequestBodyLimit.limit
    messages = iter((
        {"type": "http.request", "body": b" " * limit, "more_body": True},
        {"type": "http.request", "body": b" ", "more_body": False},
    ))
    responses = []

    async def endpoint(*_args):
        pytest.fail("oversized body reached the application")

    async def receive():
        return next(messages)

    async def send(message):
        responses.append(message)

    asyncio.run(ApiRequestBodyLimit(endpoint)(
        {"type": "http", "method": "POST", "path": "/api/v1/wallets", "headers": []},
        receive, send,
    ))
    assert responses[0]["status"] == 413


def test_mutation_body_limit_preserves_valid_body_across_stream_chunks():
    first = b'{"name":"Savings"'
    last = b"}" + b" " * (ApiRequestBodyLimit.limit - len(first) - 1)
    messages = iter((
        {"type": "http.request", "body": first, "more_body": True},
        {"type": "http.request", "body": last, "more_body": False},
    ))

    async def receive():
        return next(messages)

    async def endpoint(_scope, receive_body, _send):
        assert await receive_body() == {
            "type": "http.request", "body": first + last, "more_body": False,
        }

    async def send(_message):
        pytest.fail("valid body was rejected before reaching the application")

    asyncio.run(ApiRequestBodyLimit(endpoint)(
        {"type": "http", "method": "POST", "path": "/api/v1/wallets", "headers": []},
        receive, send,
    ))


def test_body_limit_preserves_bodyless_kyc_start(client, headers, monkeypatch):
    from app.prembly import Prembly

    subject = str(uuid4())
    monkeypatch.setenv("KYC_PROVIDER", "prembly")
    monkeypatch.setenv("PREMBLY_TEST_AUTH_SUBJECTS", subject)
    monkeypatch.setenv("PREMBLY_SECRET_KEY", "test_sk_fixture")
    monkeypatch.setenv("PREMBLY_TEST_BVN", "00000000000")

    def verify(_self, kind, number):
        assert kind == "bvn" and number == "00000000000"
        return "identity-fixture", "liveness-fixture"

    monkeypatch.setattr(Prembly, "verify", verify)
    response = client.post("/api/v1/kyc?identity_kind=bvn", headers=headers(sub=subject))
    assert response.status_code == 202
    assert response.json() == {"provider": "prembly", "status": "verified"}


@pytest.mark.parametrize(
    "overrides",
    [
        {"iss": "https://another-project.supabase.co/auth/v1"},
        {"aud": "another-api"},
        {"exp": 1},
        {"role": "service_role"},
        {"is_anonymous": True},
        {"sub": "not-a-provider-uuid"},
    ],
)
def test_invalid_claims_are_rejected(client, headers, overrides):
    response = client.get("/api/v1/me", headers=headers(**overrides))
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_missing_and_invalid_signature_are_rejected(client, headers):
    assert client.get("/api/v1/me").status_code == 401
    token = headers()["Authorization"]
    head, payload, signature = token.split(".")
    changed = ("A" if signature[0] != "A" else "B") + signature[1:]
    response = client.get("/api/v1/me", headers={"Authorization": ".".join([head, payload, changed])})
    assert response.status_code == 401


@pytest.mark.parametrize("token_kind", ["malformed", "unknown_key", "unsupported_algorithm"])
def test_invalid_jwt_headers_reject_without_disclosing_token(client, signing_key, token_kind):
    if token_kind == "malformed":
        token = "malformed-fixture-token"
    elif token_kind == "unknown_key":
        token = jwt.encode({}, signing_key, "ES256", headers={"kid": "unrecognized-fixture"})
    else:
        token = jwt.encode({}, "a" * 32, "HS256", headers={"kid": "fixture"})
    response = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert token not in response.text


def test_key_service_outage_fails_closed(client, headers, monkeypatch):
    def unavailable(url, timeout):
        raise httpx.ConnectTimeout("fixture outage", request=httpx.Request("GET", url))

    monkeypatch.setattr("app.auth.httpx.get", unavailable)
    response = client.get("/api/v1/me", headers=headers())
    assert response.status_code == 503
    assert "fixture outage" not in response.text


def test_owned_wallet_lifecycle_and_pagination(client, headers):
    owner, other = headers(), headers()
    me = client.get("/api/v1/me", headers=owner)
    assert me.json()["kyc_status"] == "unverified"
    assert me.json()["id"] == client.get("/api/v1/me", headers=owner).json()["id"]
    assert me.json()["id"] != client.get("/api/v1/me", headers=other).json()["id"]

    for name in ("Emergency", "Travel"):
        response = client.post("/api/v1/wallets", json={"name": name}, headers=owner)
        assert response.status_code == 201
    page = client.get("/api/v1/wallets?limit=1", headers=owner).json()
    item = page["items"][0]
    next_page = client.get(f"/api/v1/wallets?limit=1&after={page['next_cursor']}", headers=owner).json()
    assert len(next_page["items"]) == 1
    assert next_page["items"][0]["id"] != item["id"]
    path = f"/api/v1/wallets/{item['id']}"
    assert client.get("/api/v1/wallets", headers=other).json() == {"items": [], "next_cursor": None}
    assert client.get(path, headers=other).status_code == 404
    assert client.put(path, json={"name": "Other"}, headers=other).status_code == 404
    assert client.delete(path, headers=other).status_code == 404
    assert client.put(path, json={"name": "Holiday"}, headers=owner).json()["name"] == "Holiday"
    assert client.delete(path, headers=owner).status_code == 204
    assert client.get(path, headers=owner).status_code == 404


def test_rule_validation_and_archive_preserve_destinations(client, headers):
    owner, other = headers(), headers()
    body = {"name": "Fixture", "bank_code": "999", "account_number": "0000000012"}
    response = client.post("/api/v1/beneficiaries", json=body, headers=owner)
    assert response.status_code == 201
    beneficiary = response.json()
    assert beneficiary["account_last_four"] == "0012"
    assert "account_number" not in beneficiary
    beneficiary_path = f"/api/v1/beneficiaries/{beneficiary['id']}"
    detail = client.get(beneficiary_path, headers=owner).json()
    assert detail["created_at"] and detail["split_rule_id"] is None
    assert client.put(beneficiary_path, json={"name": "Changed"}, headers=owner).status_code == 200
    assert client.get(beneficiary_path, headers=other).status_code == 404
    assert client.put(beneficiary_path, json={"name": "Other"}, headers=other).status_code == 404
    assert client.delete(beneficiary_path, headers=other).status_code == 404
    assert client.get("/api/v1/beneficiaries", headers=other).json()["items"] == []

    body = {
        "name": "Share", "kind": "percentage", "percentage_bps": 6000,
        "beneficiary_id": beneficiary["id"],
    }
    assert client.post("/api/v1/split-rules", json=body, headers=other).status_code == 404
    assert client.post(
        "/api/v1/split-rules", json={**body, "percentage_bps": 1.5}, headers=owner
    ).status_code == 422
    rule = client.post("/api/v1/split-rules", json=body, headers=owner)
    assert rule.status_code == 201
    assert client.get(beneficiary_path, headers=owner).json()["split_rule_id"] == rule.json()["id"]
    assert client.post("/api/v1/split-rules", json=body, headers=owner).status_code == 409
    assert client.delete(beneficiary_path, headers=owner).status_code == 409
    rule_path = f"/api/v1/split-rules/{rule.json()['id']}"
    assert client.put(rule_path, json=body, headers=owner).status_code == 200
    assert client.get(rule_path, headers=other).status_code == 404
    assert client.delete(rule_path, headers=owner).status_code == 204
    assert client.get(beneficiary_path, headers=owner).json()["split_rule_id"] is None
    assert client.delete(beneficiary_path, headers=owner).status_code == 204
    export_path = "/api/v1/me/data-export?section=beneficiaries"
    exported = client.get(export_path, headers=owner).json()["items"]
    assert len(exported) == 1
    assert exported[0]["archived_at"] is not None
    assert exported[0]["account_last_four"] == "0012"
    assert "account_number" not in exported[0]
    assert client.get(export_path, headers=other).json()["items"] == []


def test_cycle_configuration_uses_authenticated_user(client, headers):
    owner, other = headers(), headers()
    path = "/api/v1/me/pay-cycle"
    assert client.put(path, json={"payday": 31, "expected_salary_kobo": 60000000}).status_code == 401
    saved = client.put(path, json={"payday": 31, "expected_salary_kobo": 60000000}, headers=owner)
    assert saved.status_code == 200
    assert saved.json() == {
        "payday": 31, "expected_salary_kobo": 60000000, "timezone": "Africa/Lagos"
    }

    db = client.app.state.db
    owner_id = client.get("/api/v1/me", headers=owner).json()["id"]
    other_id = client.get("/api/v1/me", headers=other).json()["id"]
    with db.session() as session:
        assert session.get(User, UUID(owner_id)).expected_salary_kobo == 60000000
        assert session.get(User, UUID(other_id)).expected_salary_kobo is None


def test_material_rule_changes_rearm_an_eligible_cycle(client, headers):
    owner = headers()
    user_id = UUID(client.get("/api/v1/me", headers=owner).json()["id"])
    wallet = client.post("/api/v1/wallets", json={"name": "Savings"}, headers=owner).json()
    db = client.app.state.db
    with db.session() as session:
        session.get(User, user_id).kyc_status = "verified"
        session.add(CollectionAccount(
            user_id=user_id, provider="test", provider_account_id="rules-test",
            account_number="0000000001", account_name="Fixture", bank_name="Fixture",
            available_kobo=60000000,
        ))
        cycle = PayCycle(
            user_id=user_id, period=date(2026, 12, 1),
            income_kobo=60000000, expected_salary_kobo=60000000,
        )
        session.add(cycle)
        session.commit()
        cycle_id = str(cycle.id)

    body = {"name": "Savings", "kind": "fixed", "amount_kobo": 10000, "status": "active", "wallet_id": wallet["id"]}
    created = client.post("/api/v1/split-rules", json=body, headers=owner)
    assert created.status_code == 201
    path = f"/api/v1/split-rules/{created.json()['id']}"
    assert client.put(path, json={**body, "name": "Emergency"}, headers=owner).status_code == 200
    with db.session() as session:
        jobs = session.scalars(select(Job).where(Job.kind == "auto_execute")).all()
        assert len(jobs) == 1
        assert jobs[0].payload == {"user_id": str(user_id), "cycle_id": cycle_id}

    assert client.put(path, json={**body, "amount_kobo": 20000}, headers=owner).status_code == 200
    assert client.delete(path, headers=owner).status_code == 204
    with db.session() as session:
        jobs = session.scalars(select(Job).where(Job.kind == "auto_execute")).all()
        assert len(jobs) == 2
        assert len({job.reference for job in jobs}) == 2


def test_draft_activation_requires_kyc_and_priority_is_ordered(client, headers):
    owner = headers()
    high = client.post("/api/v1/wallets", json={"name": "Emergency", "target_kobo": 2000}, headers=owner).json()
    low = client.post("/api/v1/wallets", json={"name": "Travel"}, headers=owner).json()
    route = "/api/v1/split-rules"
    def rule(wallet, priority):
        return {"name": wallet["name"], "kind": "fixed", "amount_kobo": 200,
                "wallet_id": wallet["id"], "priority": priority}
    assert client.post(route, json={**rule(high, 1), "status": "active"}, headers=owner).status_code == 403
    first = client.post(route, json=rule(low, 10), headers=owner)
    second = client.post(route, json=rule(high, 1), headers=owner)
    assert first.status_code == second.status_code == 201
    assert second.json()["status"] == "draft"
    page = client.get(f"{route}?limit=1", headers=owner).json()
    assert page["items"][0]["id"] == second.json()["id"]
    page = client.get(f"{route}?limit=1&after={page['next_cursor']}", headers=owner).json()
    assert page["items"][0]["id"] == first.json()["id"]


def test_history_downloads_and_receipts_enforce_owner(client, headers):
    from app.finance import FinanceService

    owner, other = headers(), headers()
    user = UUID(client.get("/api/v1/me", headers=owner).json()["id"])
    db = client.app.state.db
    with db.session.begin() as session:
        session.add(CollectionAccount(user_id=user, provider="test", provider_account_id="history",
                                      account_number="0000000044", account_name="Fixture", bank_name="Fixture"))
    record = FinanceService(db, {}).record_pay_in(
        provider="test", provider_account_id="history", provider_reference="history-fixture", amount_kobo=2000,
        currency="NGN", received_at=datetime.now(UTC), fee_kobo=30,
    )
    path = f"/api/v1/transactions/{record.id}"
    assert client.get(path, headers=other).status_code == 404
    assert client.get(path, headers=owner).json()["fee_kobo"] == 30
    response = client.get("/api/v1/transactions?kind=salary&q=history", headers=owner)
    assert [item["reference"] for item in response.json()["items"]] == ["history-fixture"]
    assert client.get("/api/v1/statement-download", headers=owner).text.count("history-fixture") == 1
    assert "history-fixture" not in client.get("/api/v1/statement-download", headers=other).text
    assert client.get(path + "/receipt", headers=owner).content.startswith(b"%PDF-1.4")
    assert client.get(path + "/receipt", headers=other).status_code == 404
    export = "/api/v1/me/data-export?section=transactions"
    owner_export = client.get(export, headers=owner)
    assert owner_export.headers["cache-control"] == "private, no-store"
    assert owner_export.headers["content-disposition"] == 'attachment; filename="paysplit-transactions.json"'
    assert any(item["reference"] == "history-fixture" for item in owner_export.json()["items"])
    assert client.get(export, headers=other).json()["items"] == []


def test_manual_split_requires_owner_confirmation_and_replays_same_execution(client, headers, monkeypatch):
    from app.finance import FinanceService

    monkeypatch.setenv("SPLIT_PREVIEW_SECRET", "preview-only-local-fixture-material")
    monkeypatch.setenv("VERIFIED_CYCLE_LIMIT_KOBO", "100000")
    owner, other = headers(), headers()
    user_id = UUID(client.get("/api/v1/me", headers=owner).json()["id"])
    db = client.app.state.db
    with db.session.begin() as session:
        user = session.get(User, user_id)
        user.kyc_status, user.kyc_tier = "verified", "sandbox_verified"
        wallet = Wallet(user_id=user_id, name="Fixture")
        session.add_all([wallet, CollectionAccount(
            user_id=user_id, provider="test", provider_account_id="preview-fixture",
            account_number="0000000002", account_name="Fixture", bank_name="Fixture",
        )])
        session.flush()
        session.add(SplitRule(user_id=user_id, name="Fixture", kind="fixed", amount_kobo=1000, wallet_id=wallet.id))
    pay_in = FinanceService(db, {}).record_pay_in(
        provider="test", provider_account_id="preview-fixture", provider_reference="preview-pay-in",
        amount_kobo=2000, currency="NGN", received_at=datetime.now(UTC),
    )
    path = "/api/v1/split-executions"
    data = {"cycle_id": str(pay_in.cycle_id)}
    owner["Idempotency-Key"] = other["Idempotency-Key"] = "preview-http-fixture"
    assert client.post(path, headers=owner, json=data).status_code == 422
    preview = client.post(f"{path}/preview", headers=owner, json=data)
    assert preview.status_code == 200
    data["preview_confirmation"] = preview.json()["preview_confirmation"]
    assert client.post(path, headers=other, json=data).status_code == 404
    bad_confirmation = data["preview_confirmation"][:-1] + ("a" if data["preview_confirmation"][-1] != "a" else "b")
    stale = client.post(path, headers=owner, json={**data, "preview_confirmation": bad_confirmation})
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "split_preview_stale"
    response = client.post(path, headers=owner, json=data)
    assert response.status_code == 202
    execution = response.json()["id"]
    assert client.post(path, headers=owner, json=data).json()["id"] == execution
    assert client.get(f"{path}/{execution}", headers=other).status_code == 404
    assert client.get(f"/api/v1/receipts/{execution}", headers=other).status_code == 404


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL", "").startswith("postgres"), reason="requires PostgreSQL")
def test_postgres_api_pool_saturation_recovers_after_release(signing_key, headers):
    app = create_app(Settings(database_url=os.environ["TEST_DATABASE_URL"], supabase_url=SUPABASE_URL))
    auth = headers()
    with TestClient(app) as client:
        assert client.get("/api/v1/me", headers=auth).status_code == 200
        with ExitStack() as checked_out:
            for _ in range(3):
                checked_out.enter_context(app.state.db.engine.connect())
            assert client.get("/api/v1/balances", headers=auth).status_code == 200
            assert client.get("/api/v1/dashboard", headers=auth).status_code == 200
            checked_out.enter_context(app.state.db.engine.connect())
            overloaded = client.get("/api/v1/me", headers=auth)
            assert overloaded.status_code == 503
            assert overloaded.json() == {"detail": "Database temporarily busy"}
        assert client.get("/ready").status_code == 200
        assert client.get("/api/v1/me", headers=auth).status_code == 200


def test_hosted_dispatch_probe_leaves_held_work_and_recovers_missed_tick(client, monkeypatch):
    secret = "local-dispatch-fixture-" + "a" * 24
    monkeypatch.setenv("DISPATCH_TOKEN", secret)
    monkeypatch.setenv("DISPATCH_PROBE_ONLY", "1")
    now = datetime.now(UTC)
    db = client.app.state.db
    with db.session.begin() as session:
        held = Job(kind="notify", reference="held-notice", status="queued", run_after=now - timedelta(minutes=1))
        probe = Job(kind="scheduler_probe", reference="missed-tick", status="queued", run_after=now + timedelta(minutes=5))
        session.add_all((held, probe))
        session.flush()
        held_id, probe_id = held.id, probe.id

    url = "/api/v1/internal/dispatch"
    assert client.post(url).status_code == 401
    headers = {"Authorization": f"Bearer {secret}"}
    monkeypatch.setenv("DISPATCH_PROBE_ONLY", "true")
    assert client.post(url, headers=headers).status_code == 503
    monkeypatch.setenv("DISPATCH_PROBE_ONLY", "1")
    assert client.post(url, headers=headers).json() == {"claimed": 0}
    with db.session.begin() as session:
        delayed = session.get(Job, probe_id)
        assert delayed.status == "queued" and delayed.attempts == 0
        delayed.run_after = now - timedelta(minutes=10)

    assert client.post(url, headers=headers).json() == {"claimed": 1}
    assert client.post(url, headers=headers).json() == {"claimed": 0}
    with db.session() as session:
        held, probe = session.get(Job, held_id), session.get(Job, probe_id)
        assert held.status == "queued" and held.attempts == 0
        assert probe.status == "done" and probe.attempts == 1
