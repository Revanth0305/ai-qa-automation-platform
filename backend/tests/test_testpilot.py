from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import validate_target_url
from app.services.shopflow import DEMO_PASSWORD, DEMO_TOKEN, DEMO_USER


@pytest.fixture()
def client():
    with TestClient(app) as c:
        c.post("/api/shopflow/faults/reset")
        yield c
        c.post("/api/shopflow/faults/reset")


def test_health_and_seed(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    suites = client.get("/api/suites").json()
    assert len(suites) >= 3
    names = [s["name"] for s in suites]
    assert any("E2E Checkout" in n for n in names)
    assert any("REST API" in n for n in names)


def test_shopflow_pages_render(client: TestClient):
    for path in ("/shopflow", "/shopflow/login", "/shopflow/checkout"):
        res = client.get(path)
        assert res.status_code == 200
        assert "ShopFlow" in res.text
        assert "HEALTHY MODE" in res.text


def test_ssrf_guard_blocks_private_and_metadata():
    blocked = [
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:9000/secret",
        "http://localhost/admin",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/",
        "http://user:pass@example.com/",
        "file:///etc/passwd",
        "ftp://example.com/resource",
    ]
    for url in blocked:
        safe, reason, _ = validate_target_url(url)
        assert safe is False, f"Expected blocked for {url}, got safe=True ({reason})"

    allowed_internal = ["/shopflow", "/shopflow/api/products", "/api/health"]
    for url in allowed_internal:
        safe, reason, _ = validate_target_url(url)
        assert safe is True and reason == "internal_demo"


def test_shopflow_healthy_vs_fault_injection(client: TestClient):
    # Healthy discount math
    r = client.post(
        "/shopflow/api/cart/calculate",
        json={"items": [{"product_id": 1, "qty": 1}], "coupon": "SAVE10"},
    )
    assert r.status_code == 200
    assert r.json()["discount"] == 12.0
    assert r.json()["total"] == 108.0

    # Inject invalid_discount fault
    client.post("/api/shopflow/faults", json={"invalid_discount": True})
    r_bad = client.post(
        "/shopflow/api/cart/calculate",
        json={"items": [{"product_id": 1, "qty": 1}], "coupon": "SAVE10"},
    )
    assert r_bad.status_code == 200
    assert r_bad.json()["discount"] == -12.0
    assert r_bad.json()["total"] == 132.0

    # Inject order_500 fault
    client.post("/api/shopflow/faults", json={"order_500": True})
    r_500 = client.post(
        "/shopflow/api/orders",
        headers={"Authorization": f"Bearer {DEMO_TOKEN}"},
        json={
            "customer_name": "Avery Chen",
            "customer_email": DEMO_USER["email"],
            "shipping_address": "742 Evergreen Terrace",
        },
    )
    assert r_500.status_code == 500
    assert r_500.json()["code"] == "PG_500"

    # Inject broken_search fault
    client.post("/api/shopflow/faults", json={"broken_search": True})
    r_search = client.get("/shopflow/api/products?q=keyboard")
    assert r_search.status_code == 200
    assert r_search.json()["total"] == 0


def test_api_suite_run_healthy_and_faulted_plus_exports(client: TestClient):
    suites = client.get("/api/suites").json()
    api_suite = next(s for s in suites if s["suite_type"] == "api")

    # Healthy run
    run_ok = client.post("/api/runs", json={"suite_id": api_suite["id"], "async_mode": False}).json()
    assert run_ok["status"] == "passed"
    assert run_ok["failed_tests"] == 0
    assert run_ok["pass_rate"] == 100.0

    # Faulted run catches invalid_discount & order_500
    client.post("/api/shopflow/faults", json={"invalid_discount": True, "order_500": True})
    run_bad = client.post("/api/runs", json={"suite_id": api_suite["id"], "async_mode": False}).json()
    assert run_bad["status"] == "failed"
    assert run_bad["failed_tests"] >= 2

    # Exports
    junit_res = client.get(f"/api/reports/{run_bad['id']}/junit")
    assert junit_res.status_code == 200
    root = ET.fromstring(junit_res.text)
    assert root.tag == "testsuites"

    html_res = client.get(f"/api/reports/{run_bad['id']}/html")
    assert html_res.status_code == 200
    assert "TestPilot QA Standalone Execution Report" in html_res.text

    csv_res = client.get(f"/api/reports/{run_bad['id']}/csv")
    assert csv_res.status_code == 200
    assert "test_name" in csv_res.text

    gha_res = client.get(f"/api/suites/{api_suite['id']}/export/github-actions")
    assert gha_res.status_code == 200
    assert "actions/checkout@v4" in gha_res.text

    pytest_res = client.get(f"/api/suites/{api_suite['id']}/export/pytest")
    assert pytest_res.status_code == 200
    assert "def test_" in pytest_res.text

    # Triage failure
    detail = client.get(f"/api/runs/{run_bad['id']}").json()
    failed_result = next(r for r in detail["results"] if r["status"] == "failed")
    triaged = client.patch(
        f"/api/results/{failed_result['id']}/triage",
        json={"triage_status": "bug", "triage_notes": "Confirmed discount surcharge regression"},
    ).json()
    assert triaged["triage_status"] == "bug"

    # Dashboard reflects flaky detection (passed in healthy, failed in faulted)
    dash = client.get("/api/dashboard").json()
    assert dash["kpis"]["total_runs"] >= 2
    assert dash["kpis"]["flaky_count"] >= 1


def test_ai_generator_user_story_and_openapi(client: TestClient):
    res_story = client.post(
        "/api/generator/generate",
        json={
            "input_type": "user_story",
            "title": "Checkout Coupon Flow",
            "content": "As a shopper, I want to log in, apply a SAVE10 discount coupon at checkout, and submit my order securely. Missing auth token must return 401.",
            "target_type": "auto",
            "use_llm": False,
        },
    )
    assert res_story.status_code == 200
    data = res_story.json()
    assert data["provider"] == "rules"
    cats = {c["category"] for c in data["cases"]}
    assert {"positive", "negative", "security"}.issubset(cats)

    openapi_spec = {
        "openapi": "3.0.3",
        "info": {"title": "ShopFlow API", "version": "1.0.0"},
        "paths": {
            "/shopflow/api/orders": {
                "post": {
                    "summary": "Create order",
                    "security": [{"bearerAuth": []}],
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "customer_name": {"type": "string", "example": "Avery"},
                                        "customer_email": {"type": "string", "example": "demo@shopflow.io"},
                                    },
                                }
                            }
                        }
                    },
                    "responses": {"201": {"description": "Created"}},
                }
            }
        },
    }
    res_oa = client.post(
        "/api/generator/generate",
        json={
            "input_type": "openapi",
            "title": "Orders API",
            "content": json.dumps(openapi_spec),
            "target_type": "api",
            "use_llm": False,
        },
    )
    assert res_oa.status_code == 200
    oa_cases = res_oa.json()["cases"]
    assert len(oa_cases) >= 3
    assert any(c["category"] == "security" for c in oa_cases)


def test_shopflow_auth_and_security(client: TestClient):
    # Missing token returns 401
    assert client.get("/shopflow/api/orders").status_code == 401
    # Wrong password returns 401
    bad_login = client.post("/shopflow/api/auth/login", json={"email": DEMO_USER["email"], "password": "wrong"})
    assert bad_login.status_code == 401
    # Valid login returns token
    ok_login = client.post(
        "/shopflow/api/auth/login",
        json={"email": DEMO_USER["email"], "password": DEMO_PASSWORD},
    )
    assert ok_login.status_code == 200
    assert ok_login.json()["token"] == DEMO_TOKEN
    # XSS rejected
    xss = client.post(
        "/shopflow/api/orders",
        headers={"Authorization": f"Bearer {DEMO_TOKEN}"},
        json={
            "customer_name": "<script>alert('xss')</script>",
            "customer_email": DEMO_USER["email"],
            "shipping_address": "123 Main St",
        },
    )
    assert xss.status_code == 400
