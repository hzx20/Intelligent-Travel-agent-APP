"""Local request and durable log-correlation checks with stubbed providers."""

import json
import logging
from uuid import UUID, uuid4

from sqlalchemy import create_engine, inspect, text

from app import main
from app.core.plan_requests import MAX_PLAN_BODY_BYTES, plan_job_ref
from app.db import database
from app.db.models import PlanGenerationJob
from app.schemas import MAX_PLAN_INPUT_BYTES, MAX_PLAN_MESSAGES, MAX_PLAN_USER_INPUT_CHARS
from app.services import clarify, plan_jobs


def test_legacy_contract_and_shared_history_guard(client, monkeypatch):
    c, _ = client
    seen_roles = []

    async def fake_chat(messages, **kwargs):
        seen_roles.extend(message["role"] for message in messages)
        return json.dumps({"collected": {"destination": "杭州", "days": 2}})

    async def fake_itinerary(collected):
        return {"received": collected}

    monkeypatch.setattr(clarify, "chat", fake_chat)
    monkeypatch.setattr(main, "generate_itinerary", fake_itinerary)
    body = {"user_input": "杭州两日", "history": [{"role": "system", "content": "旧客户端消息"}]}
    reply = c.post("/api/clarify", json=body)
    assert reply.status_code == 200
    assert reply.json() == {
        "collected": {"destination": "杭州", "days": 2}, "missing": [], "question": None, "done": True,
    }
    assert seen_roles == ["system", "user", "user"]
    collected = reply.json()["collected"]
    assert c.post("/api/itinerary", json={"collected": collected}).json() == {"received": collected}
    assert c.post("/api/clarify", json={**body, "user_input": "行" * (MAX_PLAN_USER_INPUT_CHARS + 1)}).status_code == 422
    assert c.post("/api/clarify", json={**body, "history": body["history"] * (MAX_PLAN_MESSAGES + 1)}).status_code == 422
    assert c.post("/api/itinerary", json={"collected": {"preferences": "远" * MAX_PLAN_INPUT_BYTES}}).status_code == 422
    assert c.post("/api/plan/jobs", json={**body, "history": [{"role": "user"}]}).status_code == 422
    assert seen_roles == ["system", "user", "user"]


def test_wire_limit_covers_known_and_unknown_request_length(client, monkeypatch):
    c, _ = client

    async def unexpected_call(collected):
        raise AssertionError("oversized payload reached the provider")

    monkeypatch.setattr(main, "generate_itinerary", unexpected_call)
    padding = b"a" * MAX_PLAN_BODY_BYTES
    headers = {"Content-Type": "application/json"}
    for request_body in (b'{"collected":{},"padding":"' + padding + b'"}',
                         (piece for piece in (b'{"collected":{},"padding":"', padding, b'"}'))):
        reply = c.post("/api/itinerary", content=request_body, headers=headers)
        assert reply.status_code == 413
        assert UUID(hex=reply.headers["X-Request-ID"])


def test_legacy_failure_logs_type_without_model_message(client, monkeypatch, caplog):
    c, _ = client

    async def provider_error(collected):
        raise RuntimeError("synthetic private provider detail")

    monkeypatch.setattr(main, "generate_itinerary", provider_error)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        reply = c.post("/api/itinerary", json={"collected": {}})
    assert reply.status_code == 500
    assert f'plan_legacy_failed request_id={reply.headers["X-Request-ID"]} error_type=RuntimeError' in caplog.text
    assert "synthetic private provider detail" not in caplog.text


def test_durable_job_correlation_joins_replays_without_logging_guest_secrets(client, monkeypatch, caplog):
    c, sessions = client
    guest_key = str(uuid4())
    body = {"guest_key": guest_key, "request_id": str(uuid4()), "user_input": "示例私密行程"}

    async def fake_updates(state):
        yield "clarify", {"done": False, "question": "补充天数"}, []

    monkeypatch.setattr(plan_jobs, "iter_updates", fake_updates)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        headers = {"X-Request-ID": "not-a-server-identifier"}
        first = c.post("/api/plan/jobs/create", json=body, headers=headers)
        replay = c.post("/api/plan/jobs/create", json=body)
        assert (first.status_code, replay.status_code) == (201, 200)
        assert replay.json() == first.json()
        job_id = first.json()["job_id"]
        origin = first.headers["X-Request-ID"]
        replay_id = replay.headers["X-Request-ID"]
        assert UUID(hex=origin) and UUID(hex=replay_id) and origin != replay_id
        with sessions() as db:
            assert db.get(PlanGenerationJob, job_id).origin_request_id == origin
        c.delete(f"/api/plan/jobs/{job_id}")
    ref = plan_job_ref(job_id)
    assert f"route=/api/plan/jobs/create status=201 job_ref={ref}" in caplog.text
    assert f"route=/api/plan/jobs/create status=200 job_ref={ref}" in caplog.text
    assert f"event=started request_id={origin} job_ref={ref} attempt=1" in caplog.text
    assert f"event=finished request_id={origin} job_ref={ref} attempt=1" in caplog.text
    for secret in (job_id, guest_key, body["request_id"], body["user_input"], headers["X-Request-ID"]):
        assert secret not in caplog.text


def test_old_job_schema_adds_optional_origin_without_rewriting_existing_rows(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy-plan.db'}")
    monkeypatch.setattr(database, "engine", engine)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE plan_generation_jobs (id VARCHAR(32) PRIMARY KEY)"))
            conn.execute(text("INSERT INTO plan_generation_jobs (id) VALUES ('legacy')"))
        database._add_missing_columns()
        database._add_missing_columns()
        assert [c["name"] for c in inspect(engine).get_columns("plan_generation_jobs")] == ["id", "origin_request_id"]
        with engine.connect() as conn:
            assert conn.execute(text("SELECT id, origin_request_id FROM plan_generation_jobs")).one() == ("legacy", None)
    finally:
        engine.dispose()


def test_uvicorn_access_log_redacts_job_paths_only(client, caplog):
    job_id = uuid4().hex
    access = logging.getLogger("uvicorn.access")
    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        access.info('%s - "%s %s HTTP/%s" %d', "127.0.0.1", "GET",
                    f"/travel/api/plan/jobs/{job_id}?since=3", "1.1", 404)
        access.info('%s - "%s %s HTTP/%s" %d', "127.0.0.1", "GET",
                    "/api/plan/jobs/active", "1.1", 200)
    assert 'GET /travel/api/plan/jobs/{job_id} HTTP/1.1' in caplog.text
    assert 'GET /api/plan/jobs/active HTTP/1.1' in caplog.text
    assert job_id not in caplog.text and "?since=3" not in caplog.text
