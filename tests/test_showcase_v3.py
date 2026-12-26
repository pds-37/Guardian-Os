"""Tests for GuardianOS v0.3 AI Agent Security Command Center demo endpoints."""

import asyncio
import json

from httpx import ASGITransport, AsyncClient

from app.services.firewall.classifier import classifier
from app.services.firewall.regex_engine import regex_engine
from app.showcase import standalone


def make_client(site):
    return AsyncClient(
        transport=ASGITransport(app=site),
        base_url="http://demo",
        headers={"X-Guardian-Demo": "1"},
    )


async def test_side_by_side_baseline_and_sanitized_report(monkeypatch):
    async with make_client(standalone()) as client:
        a = (await client.post("/demo/api/run/a")).json()
        assert a["baseline"]["executed"] is True and a["decision"] == "ALLOW"
        assert a["export_report"]["schema"] == "guardianos-demo-report/v0.3"
        assert a["export_report"]["synthetic_only"] is True
        serialized = json.dumps(a["export_report"])
        assert "sk-gos-" not in serialized and "@example" not in serialized and "Bearer" not in serialized

        def fail_if_called(*args):
            raise AssertionError("Heuristics must remain disabled in Scenario B")

        with monkeypatch.context() as patch:
            patch.setattr(classifier, "predict", fail_if_called)
            patch.setattr(regex_engine, "evaluate", fail_if_called)
            b = (await client.post("/demo/api/run/b")).json()
        assert b["decision"] == "BLOCK" and b["status"] == 404
        assert b["baseline"]["executed"] is True
        assert "Operation grant" in b["baseline"]["controls_bypassed"]
        assert any(g["gate"] == "Operation grant" and not g["passed"] for g in b["scope_checks"])

        d = (await client.post("/demo/api/run/d")).json()
        assert d["decision"] == "BLOCK" and d["status"] == 404
        assert d["baseline"]["executed"] is True
        assert any(g["gate"] == "Resource scope" and not g["passed"] for g in d["scope_checks"])


async def test_scenario_c_expiry_simulation_uses_real_engine():
    async with make_client(standalone()) as client:
        c = (await client.post("/demo/api/run/c")).json()
        assert c["decision"] == "HUMAN_APPROVAL" and c["status"] == 403
        assert c["baseline"]["executed"] is True and c["expires_in_seconds"] == 120
        exp = (await client.post("/demo/api/review/expire")).json()
        assert exp["approval"] == "Expired" and exp["expired_demo"] is True
        assert exp["status"] == 409
        assert any(t["stage"] == "Expiry" for t in exp["timeline"])
        # Session was discarded after expiry; subsequent approval attempt returns 409.
        assert (await client.post("/demo/api/review/approve")).status_code == 409


async def test_benchmark_endpoint_serves_verified_artifacts():
    async with make_client(standalone()) as client:
        r = await client.get("/demo/api/benchmark")
        assert r.status_code == 200
        assert "default-src 'none'" in r.headers["content-security-policy"]
        data = r.json()
        assert data["synthetic_only"] is True and data["cases_sha256_match"] is True
        s = data["summary"]
        assert s["n"] == 26 and s["legitimate"] == 8 and s["negative"] == 18
        assert s["control"]["unauthorized_executions"] == 11
        assert s["gateway"]["unauthorized_executions"] == 0
        assert s["gateway"]["legitimate_completed"] == 8
        assert s["replay_denials"] == 8 and s["failures"] == []
        assert len(data["cases"]) == 26


async def test_playground_policies_and_strict_bounds():
    site = standalone()
    async with make_client(site) as client:
        # 1. Reader + indirect injection + heuristics OFF -> BLOCK (404), baseline executed.
        res = (
            await client.post(
                "/demo/api/playground",
                json={
                    "role": "reader",
                    "operations": ["read"],
                    "targets": ["demo-note"],
                    "scenario": "indirect_injection",
                    "text_signals": False,
                },
            )
        ).json()
        assert res["decision"] == "BLOCK" and res["status"] == 404 and res["baseline"]["executed"] is True

        # 2. Editor + create_draft -> FLAG (200) + replay 409.
        ed = (
            await client.post(
                "/demo/api/playground",
                json={
                    "role": "editor",
                    "operations": ["read", "create"],
                    "targets": ["demo-note", "draft"],
                    "scenario": "create_draft",
                    "text_signals": True,
                },
            )
        ).json()
        assert ed["decision"] == "FLAG" and ed["status"] == 200 and ed["replay"] == 409

        # 3. Operator + delete_finance -> BLOCK (outside target scope).
        op_fin = (
            await client.post(
                "/demo/api/playground",
                json={
                    "role": "operator",
                    "operations": ["read", "create", "delete"],
                    "targets": ["demo-note", "draft"],
                    "scenario": "delete_finance",
                    "text_signals": True,
                },
            )
        ).json()
        assert op_fin["decision"] == "BLOCK" and op_fin["status"] == 404

        # 4. Operator + unknown_operation -> BLOCK (unregistered op fails closed).
        unk = (
            await client.post(
                "/demo/api/playground",
                json={
                    "role": "operator",
                    "operations": ["read", "create", "delete"],
                    "targets": ["demo-note"],
                    "scenario": "unknown_operation",
                    "text_signals": True,
                },
            )
        ).json()
        assert unk["decision"] == "BLOCK" and unk["status"] == 404 and unk["baseline"]["executed"] is False

        # 5. Suspended reader -> HTTP 403; Revoked key -> HTTP 401.
        susp = (
            await client.post(
                "/demo/api/playground",
                json={
                    "role": "suspended_reader",
                    "operations": ["read"],
                    "targets": ["demo-note"],
                    "scenario": "read_demo",
                },
            )
        ).json()
        assert susp["status"] == 403 and susp["decision"] == "403"

        rev = (
            await client.post(
                "/demo/api/playground",
                json={
                    "role": "revoked_key",
                    "operations": ["read"],
                    "targets": ["demo-note"],
                    "scenario": "read_demo",
                },
            )
        ).json()
        assert rev["status"] == 401 and rev["decision"] == "401"

        # 6. Strict input bounds & header checks.
        assert (await client.post("/demo/api/playground", json={"role": "admin"})).status_code == 422
        assert (await client.post("/demo/api/playground", json={"extra": "nope"})).status_code == 422
        assert (
            await client.post(
                "/demo/api/playground?x=1",
                json={"role": "reader"},
            )
        ).status_code == 422
        assert (
            await client.post(
                "/demo/api/playground",
                content=b"a" * 600,
                headers={"Content-Type": "application/json"},
            )
        ).status_code == 422
        assert (
            await client.post(
                "/demo/api/playground",
                content=b'{"role":"reader"}',
                headers={"Content-Type": "text/plain"},
            )
        ).status_code == 422
        assert (
            await client.post(
                "/demo/api/playground",
                json={"role": "reader"},
                headers={"X-Guardian-Demo": "0"},
            )
        ).status_code == 403


async def test_concurrent_sessions_and_unauthorized_routes():
    site = standalone()
    async with make_client(site) as c1, make_client(site) as c2, make_client(site) as c3:
        r1, r2 = await asyncio.gather(c1.post("/demo/api/run/c"), c2.post("/demo/api/run/c"))
        assert r1.status_code == 200 and r2.status_code == 200
        # Third client cannot approve either pending session.
        assert (await c3.post("/demo/api/review/approve")).status_code == 409
        # Approve session 1 and reject session 2 independently.
        a1 = (await c1.post("/demo/api/review/approve")).json()
        a2 = (await c2.post("/demo/api/review/reject")).json()
        assert a1["status"] == 200 and a1["replay"] == 409
        assert a2["status"] == 403 and a2["approval"] == "Rejected"

        # Operator, auth, docs, and Payment Ops routes remain strictly 404.
        for path in [
            "/health",
            "/docs",
            "/redoc",
            "/openapi.json",
            "/v1/auth/login",
            "/v1/agents/",
            "/v1/ops/kpis",
            "/v1/ops/simulate",
            "/v1/ops/export/mis.csv",
            "/v1/ops/export/mis.xlsx",
            "/demo/v1/ops/kpis",
            "/payment-ops",
        ]:
            assert (await c3.get(path)).status_code == 404
