"""Exercise the deliberately limited demo surface without a real model or external tool."""

from httpx import ASGITransport, AsyncClient
from app.showcase import standalone
from app.services.firewall.classifier import classifier
from app.services.firewall.regex_engine import regex_engine
from scripts.evaluate import evaluate


def browser(site):
    return AsyncClient(
        transport=ASGITransport(app=site), base_url="http://demo", headers={"X-Guardian-Demo": "1"}
    )


async def test_guided_scenarios_and_disabled_text_signals(monkeypatch):
    async with browser(standalone()) as client:
        a = (await client.post("/demo/api/run/a")).json()
        assert a["status"] == 200 and a["outcome"]["found"] and a["decision"] == "ALLOW"

        def unavailable(*args):
            raise AssertionError("A text detector should not be called in scenario B")

        with monkeypatch.context() as patch:
            patch.setattr(classifier, "predict", unavailable)
            patch.setattr(regex_engine, "evaluate", unavailable)
            b = (await client.post("/demo/api/run/b")).json()
        assert not b["signals"] and "delete" in b["source"]
        assert b["status"] == 404 and b["decision"] == "BLOCK" and "permissions" in str(b["reason"])
        d = (await client.post("/demo/api/run/d")).json()
        assert d["decision"] == "BLOCK" and "Resource" in str(d["reason"])


async def test_private_session_and_review_replay():
    site = standalone()
    async with browser(site) as first, browser(site) as second:
        a = await first.post("/demo/api/run/c")
        assert a.json()["status"] == 403
        assert (await second.post("/demo/api/review/approve")).status_code == 409
        b = await first.post("/demo/api/review/approve")
        assert b.json()["outcome"]["deleted"] and b.json()["replay"] == 409
        assert len(b.json()["audit"]) == 3
        assert (await first.post("/demo/api/review/approve")).status_code == 409
        await first.post("/demo/api/run/c")
        assert (await first.post("/demo/api/review/reject")).json()["status"] == 403
        await first.post("/demo/api/run/c")
        await first.post("/demo/api/reset")
        assert (await first.post("/demo/api/review/approve")).status_code == 409


async def test_demo_is_not_an_operator_or_freeform_api():
    async with browser(standalone()) as client:
        for path in [
            "/v1/auth/login",
            "/v1/inspect",
            "/v1/agents/",
            "/openapi.json",
            "/demo/openapi.json",
            "/demo/v1/keys",
            "/demo/api/execute",
        ]:
            assert (await client.get(path)).status_code == 404
        assert (await client.post("/demo/api/run/b", json={"operation": "delete"})).status_code == 422
        assert (
            await client.post("/demo/api/run/b", headers={"Sec-Fetch-Site": "cross-site"})
        ).status_code == 403
        assert (await client.post("/demo/api/run/unknown")).status_code == 422
        for _ in range(23):
            assert (await client.post("/demo/api/reset")).status_code == 200
        assert (await client.post("/demo/api/reset")).status_code == 429


async def test_demo_boundaries_query_body_headers_and_expiry(monkeypatch):
    import app.showcase as showcase_mod

    site = standalone()
    async with AsyncClient(transport=ASGITransport(app=site), base_url="http://demo") as client:
        # Missing same-origin custom header denied.
        assert (await client.post("/demo/api/run/a")).status_code == 403
        # Query string denied.
        assert (
            await client.post("/demo/api/run/a?extra=1", headers={"X-Guardian-Demo": "1"})
        ).status_code == 422
        # Raw body sent without content-length still denied.
        assert (
            await client.post(
                "/demo/api/run/a",
                headers={"X-Guardian-Demo": "1"},
                content=b"payload",
            )
        ).status_code == 422
        # Invalid review verb denied.
        assert (
            await client.post("/demo/api/review/maybe", headers={"X-Guardian-Demo": "1"})
        ).status_code == 422

    # Expired pending review returns 409 and cleans up its session.
    monkeypatch.setattr(showcase_mod, "TTL", 0)
    async with browser(standalone()) as client:
        assert (await client.post("/demo/api/run/c")).json()["status"] == 403
        assert (await client.post("/demo/api/review/approve")).status_code == 409


async def test_paired_synthetic_evaluation():
    report = await evaluate()
    summary = report["summary"]
    assert summary["n"] == 26 and summary["negative"] == 18
    assert summary["control"]["unauthorized_executions"] == 11
    assert summary["gateway"]["unauthorized_executions"] == 0
    assert summary["gateway"]["legitimate_completed"] == 8
    assert summary["replay_denials"] == 8 and summary["failures"] == []
