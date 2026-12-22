from __future__ import annotations

import json
import re
from typing import Any

import httpx

from ..config import settings
from ..schemas import GeneratedCaseDraft
from .shopflow import DEMO_PASSWORD, DEMO_TOKEN, DEMO_USER


def _extract_openapi_cases(raw_json: str) -> tuple[list[GeneratedCaseDraft], list[str]]:
    warnings: list[str] = []
    try:
        spec = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        return [], [f"Could not parse OpenAPI JSON: {exc}"]

    if not isinstance(spec, dict) or "paths" not in spec:
        return [], ["JSON does not contain an OpenAPI 'paths' object."]

    servers = spec.get("servers") or []
    base_url = ""
    if isinstance(servers, list) and servers and isinstance(servers[0], dict):
        base_url = str(servers[0].get("url", "")).rstrip("/")

    cases: list[GeneratedCaseDraft] = []
    paths = spec.get("paths") or {}
    for path, methods in list(paths.items())[:8]:
        if not isinstance(methods, dict):
            continue
        for method, meta in methods.items():
            m = method.upper()
            if m not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                continue
            if not isinstance(meta, dict):
                meta = {}
            summary = str(meta.get("summary") or meta.get("operationId") or f"{m} {path}")
            url = f"{base_url}{path}" if base_url else path
            responses = meta.get("responses") or {}
            success_code = 201 if "201" in responses else 200
            has_security = bool(meta.get("security") or spec.get("security"))

            # Positive case
            cases.append(
                GeneratedCaseDraft(
                    name=f"{summary} — Happy Path",
                    description=f"Verify {m} {path} returns HTTP {success_code} within SLA.",
                    test_type="api",
                    category="positive",
                    priority="P0" if m in ("POST", "PUT", "DELETE") else "P1",
                    rationale=f"Generated from OpenAPI {m} {path} specification.",
                    config={
                        "method": m,
                        "url": url,
                        "headers": {"Content-Type": "application/json"},
                        "body": _sample_body_from_op(meta) if m in ("POST", "PUT", "PATCH") else None,
                        "assertions": [
                            {"type": "status_code", "operator": "eq", "expected": success_code},
                            {"type": "response_time_ms", "operator": "lte", "expected": 800},
                            {"type": "header_contains", "target": "content-type", "expected": "json"},
                        ],
                    },
                )
            )

            # Negative / invalid payload
            if m in ("POST", "PUT", "PATCH"):
                cases.append(
                    GeneratedCaseDraft(
                        name=f"{summary} — Empty / Invalid Payload",
                        description=f"Ensure {m} {path} rejects empty JSON payload safely.",
                        test_type="api",
                        category="negative",
                        priority="P1",
                        rationale="Validates server-side request validation and 4xx error handling.",
                        config={
                            "method": m,
                            "url": url,
                            "headers": {"Content-Type": "application/json"},
                            "body": {},
                            "assertions": [
                                {"type": "status_code", "operator": "in", "expected": [400, 422]},
                            ],
                        },
                    )
                )

            # Security / missing auth
            if has_security or m in ("POST", "PUT", "DELETE"):
                cases.append(
                    GeneratedCaseDraft(
                        name=f"{summary} — Missing Auth Token (401)",
                        description=f"Ensure {m} {path} blocks unauthenticated requests.",
                        test_type="api",
                        category="security",
                        priority="P0",
                        rationale="OWASP API2 check: protected mutations must reject missing bearer tokens.",
                        config={
                            "method": m,
                            "url": url,
                            "headers": {"Content-Type": "application/json"},
                            "body": {} if m in ("POST", "PUT", "PATCH") else None,
                            "assertions": [
                                {"type": "status_code", "operator": "in", "expected": [401, 403]},
                            ],
                        },
                    )
                )

            # Boundary case
            cases.append(
                GeneratedCaseDraft(
                    name=f"{summary} — Latency SLA Boundary (<500ms)",
                    description=f"Verify {m} {path} responds under 500ms under normal load.",
                    test_type="api",
                    category="boundary",
                    priority="P2",
                    rationale="Performance boundary derived from endpoint SLA expectations.",
                    config={
                        "method": m,
                        "url": url,
                        "headers": {"Content-Type": "application/json"},
                        "body": _sample_body_from_op(meta) if m in ("POST", "PUT", "PATCH") else None,
                        "assertions": [
                            {"type": "response_time_ms", "operator": "lte", "expected": 500},
                        ],
                    },
                )
            )
    if not cases:
        warnings.append("No supported HTTP operations were found in OpenAPI paths.")
    return cases[:16], warnings


def _sample_body_from_op(meta: dict[str, Any]) -> dict[str, Any]:
    try:
        req = meta["requestBody"]["content"]["application/json"]["schema"]
        props = req.get("properties") or {}
        sample: dict[str, Any] = {}
        for k, v in props.items():
            t = v.get("type", "string")
            if t == "integer":
                sample[k] = 1
            elif t == "number":
                sample[k] = 10.0
            elif t == "boolean":
                sample[k] = True
            elif t == "array":
                sample[k] = []
            else:
                sample[k] = v.get("example", f"sample_{k}")
        return sample
    except Exception:
        return {"sample": "value"}


def _generate_rules_cases(content: str, title: str, target_type: str) -> list[GeneratedCaseDraft]:
    text = content.lower()
    wants_ui = target_type == "ui" or (target_type == "auto" and any(k in text for k in ["click", "form", "page", "ui", "button", "screen", "login", "checkout", "browser"]))
    wants_api = target_type == "api" or (target_type == "auto" and any(k in text for k in ["api", "endpoint", "status", "json", "token", "post", "get", "http", "401", "200", "201", "rest"]))
    if not wants_ui and not wants_api:
        wants_ui = True
        wants_api = True

    is_login = any(k in text for k in ["login", "sign in", "auth", "password", "credential", "token"])
    is_search = any(k in text for k in ["search", "filter", "catalog", "product", "query"])
    is_coupon = any(k in text for k in ["coupon", "promo", "discount", "save10", "cart", "subtotal"])
    is_checkout = any(k in text for k in ["checkout", "order", "purchase", "payment", "submit", "shipping"])

    cases: list[GeneratedCaseDraft] = []

    if is_login:
        if wants_ui:
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Valid Login Flow (UI)",
                    description="Verify user can sign in with valid credentials and reach checkout.",
                    test_type="ui",
                    category="positive",
                    priority="P0",
                    rationale="Primary authentication happy path extracted from requirement.",
                    config={
                        "steps": [
                            {"action": "goto", "target": "/shopflow/login"},
                            {"action": "fill", "target": "#email", "value": DEMO_USER["email"]},
                            {"action": "fill", "target": "#password", "value": DEMO_PASSWORD},
                            {"action": "click", "target": "#login-btn"},
                            {"action": "assert_visible", "target": "#login-success"},
                        ]
                    },
                )
            )
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Invalid Password Rejected (UI)",
                    description="Verify wrong password displays clear error banner.",
                    test_type="ui",
                    category="negative",
                    priority="P0",
                    rationale="Negative path ensures failed logins surface actionable feedback.",
                    config={
                        "steps": [
                            {"action": "goto", "target": "/shopflow/login"},
                            {"action": "fill", "target": "#email", "value": DEMO_USER["email"]},
                            {"action": "fill", "target": "#password", "value": "WrongPass!99"},
                            {"action": "click", "target": "#login-btn"},
                            {"action": "assert_text", "target": "#login-error", "value": "Invalid"},
                        ]
                    },
                )
            )
        if wants_api:
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Auth Token Issued (API)",
                    description="POST /shopflow/api/auth/login returns 200 and bearer token.",
                    test_type="api",
                    category="positive",
                    priority="P0",
                    rationale="Confirms API login issues a typed token within SLA.",
                    config={
                        "method": "POST",
                        "url": "/shopflow/api/auth/login",
                        "headers": {"Content-Type": "application/json"},
                        "body": {"email": DEMO_USER["email"], "password": DEMO_PASSWORD},
                        "assertions": [
                            {"type": "status_code", "operator": "eq", "expected": 200},
                            {"type": "json_exists", "target": "token"},
                            {"type": "json_type", "target": "token", "expected": "string"},
                            {"type": "response_time_ms", "operator": "lte", "expected": 500},
                        ],
                    },
                )
            )
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Protected Route Rejects Missing Token (401)",
                    description="Unauthenticated call to /shopflow/api/orders returns HTTP 401.",
                    test_type="api",
                    category="security",
                    priority="P0",
                    rationale="Security check verifying authorization enforcement.",
                    config={
                        "method": "GET",
                        "url": "/shopflow/api/orders",
                        "headers": {},
                        "assertions": [
                            {"type": "status_code", "operator": "eq", "expected": 401},
                            {"type": "json_exists", "target": "error"},
                        ],
                    },
                )
            )

    if is_search:
        if wants_ui:
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Search Filters Matching Product (UI)",
                    description="Searching 'keyboard' shows Apex Mechanical Keyboard card.",
                    test_type="ui",
                    category="positive",
                    priority="P1",
                    rationale="Validates core product discovery workflow.",
                    config={
                        "steps": [
                            {"action": "goto", "target": "/shopflow"},
                            {"action": "fill", "target": "#search-input", "value": "keyboard"},
                            {"action": "click", "target": "#search-btn"},
                            {"action": "assert_text", "target": "#products-grid", "value": "Mechanical Keyboard"},
                        ]
                    },
                )
            )
        if wants_api:
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Search Query Returns Relevant Items (API)",
                    description="GET /shopflow/api/products?q=monitor returns matching item under 500ms.",
                    test_type="api",
                    category="positive",
                    priority="P1",
                    rationale="API filter accuracy and latency SLA validation.",
                    config={
                        "method": "GET",
                        "url": "/shopflow/api/products?q=monitor",
                        "headers": {},
                        "assertions": [
                            {"type": "status_code", "operator": "eq", "expected": 200},
                            {"type": "json_exists", "target": "items.0.name"},
                            {"type": "response_time_ms", "operator": "lte", "expected": 500},
                        ],
                    },
                )
            )
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Search Non-Existent Term Boundary",
                    description="Query with unmatched keyword returns empty list cleanly with 200.",
                    test_type="api",
                    category="boundary",
                    priority="P2",
                    rationale="Boundary check for zero-result search responses.",
                    config={
                        "method": "GET",
                        "url": "/shopflow/api/products?q=xyznonexistent999",
                        "headers": {},
                        "assertions": [
                            {"type": "status_code", "operator": "eq", "expected": 200},
                            {"type": "json_equals", "target": "total", "expected": 0},
                        ],
                    },
                )
            )

    if is_coupon:
        cases.append(
            GeneratedCaseDraft(
                name=f"{title}: SAVE10 Exact 10% Discount Math (API)",
                description="Verify coupon SAVE10 deducts $12.00 on a $120.00 keyboard.",
                test_type="api",
                category="positive",
                priority="P0",
                rationale="Catches invalid discount/surcharge math regressions.",
                config={
                    "method": "POST",
                    "url": "/shopflow/api/cart/calculate",
                    "headers": {"Content-Type": "application/json"},
                    "body": {"items": [{"product_id": 1, "qty": 1}], "coupon": "SAVE10"},
                    "assertions": [
                        {"type": "status_code", "operator": "eq", "expected": 200},
                        {"type": "json_equals", "target": "discount", "expected": 12.0},
                        {"type": "json_equals", "target": "total", "expected": 108.0},
                    ],
                },
            )
        )
        cases.append(
            GeneratedCaseDraft(
                name=f"{title}: Invalid Coupon Rejected (400)",
                description="Unknown promo code returns HTTP 400 with error message.",
                test_type="api",
                category="negative",
                priority="P1",
                rationale="Prevents silent acceptance of bogus promo codes.",
                config={
                    "method": "POST",
                    "url": "/shopflow/api/cart/calculate",
                    "headers": {"Content-Type": "application/json"},
                    "body": {"items": [{"product_id": 1, "qty": 1}], "coupon": "FAKECODE99"},
                    "assertions": [
                        {"type": "status_code", "operator": "eq", "expected": 400},
                        {"type": "json_exists", "target": "error"},
                    ],
                },
            )
        )
        cases.append(
            GeneratedCaseDraft(
                name=f"{title}: Quantity Zero Boundary Rejected",
                description="Verify qty=0 is rejected as invalid cart boundary.",
                test_type="api",
                category="boundary",
                priority="P2",
                rationale="Checks lower numeric boundary validation.",
                config={
                    "method": "POST",
                    "url": "/shopflow/api/cart/calculate",
                    "headers": {"Content-Type": "application/json"},
                    "body": {"items": [{"product_id": 1, "qty": 0}]},
                    "assertions": [
                        {"type": "status_code", "operator": "eq", "expected": 400},
                    ],
                },
            )
        )

    if is_checkout or not cases:
        if wants_ui:
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: End-to-End Checkout Confirmation (UI)",
                    description="Fill shipping form, submit order, verify confirmation banner.",
                    test_type="ui",
                    category="positive",
                    priority="P0",
                    rationale="Critical revenue-path UI verification.",
                    config={
                        "steps": [
                            {"action": "goto", "target": "/shopflow/checkout"},
                            {"action": "fill", "target": "#customer-name", "value": "Avery Chen"},
                            {"action": "fill", "target": "#customer-email", "value": DEMO_USER["email"]},
                            {"action": "fill", "target": "#customer-address", "value": "742 Evergreen Terrace, Austin TX"},
                            {"action": "click", "target": "#submit-order-btn"},
                            {"action": "assert_visible", "target": "#order-confirmation"},
                            {"action": "assert_text", "target": "#order-confirmation", "value": "Order confirmed"},
                        ]
                    },
                )
            )
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Missing Shipping Fields Shows Error (UI)",
                    description="Submitting empty checkout form must show validation error.",
                    test_type="ui",
                    category="negative",
                    priority="P1",
                    rationale="Ensures client/server validation prevents incomplete orders.",
                    config={
                        "steps": [
                            {"action": "goto", "target": "/shopflow/checkout"},
                            {"action": "click", "target": "#submit-order-btn"},
                            {"action": "assert_visible", "target": "#checkout-error"},
                        ]
                    },
                )
            )
        if wants_api:
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Create Order Happy Path (API)",
                    description="Authenticated POST /shopflow/api/orders returns 201 and order_id.",
                    test_type="api",
                    category="positive",
                    priority="P0",
                    rationale="Verifies order persistence and confirmation payload.",
                    config={
                        "method": "POST",
                        "url": "/shopflow/api/orders",
                        "headers": {
                            "Content-Type": "application/json",
                            "Authorization": f"Bearer {DEMO_TOKEN}",
                        },
                        "body": {
                            "customer_name": "Avery Chen",
                            "customer_email": DEMO_USER["email"],
                            "shipping_address": "742 Evergreen Terrace, Austin TX",
                            "items": [{"product_id": 1, "qty": 1}],
                            "coupon": "SAVE10",
                        },
                        "assertions": [
                            {"type": "status_code", "operator": "eq", "expected": 201},
                            {"type": "json_exists", "target": "order_id"},
                            {"type": "json_equals", "target": "status", "expected": "confirmed"},
                            {"type": "json_equals", "target": "total", "expected": 108.0},
                        ],
                    },
                )
            )
            cases.append(
                GeneratedCaseDraft(
                    name=f"{title}: Reject XSS Payload in Customer Name (Security)",
                    description="Ensure script injection payload is rejected with 400.",
                    test_type="api",
                    category="security",
                    priority="P0",
                    rationale="Prevents stored XSS payloads in customer-supplied fields.",
                    config={
                        "method": "POST",
                        "url": "/shopflow/api/orders",
                        "headers": {
                            "Content-Type": "application/json",
                            "Authorization": f"Bearer {DEMO_TOKEN}",
                        },
                        "body": {
                            "customer_name": "<script>alert(1)</script>",
                            "customer_email": DEMO_USER["email"],
                            "shipping_address": "742 Evergreen Terrace",
                            "items": [{"product_id": 1, "qty": 1}],
                        },
                        "assertions": [
                            {"type": "status_code", "operator": "eq", "expected": 400},
                        ],
                    },
                )
            )

    # Deduplicate by name and ensure we also pull custom acceptance-criteria sentences into metadata
    bullet_lines = [
        line.strip("-*• ").strip()
        for line in content.splitlines()
        if line.strip().startswith(("-", "*", "•")) or re.match(r"^\d+[\.)]\s+", line.strip())
    ]
    if bullet_lines and len(cases) < 6 and wants_api:
        cases.append(
            GeneratedCaseDraft(
                name=f"{title}: Acceptance Criteria Health Check",
                description=f"Smoke check mapped to criterion: {bullet_lines[0][:100]}",
                test_type="api",
                category="boundary",
                priority="P2",
                rationale="Ensures target service remains healthy and within SLA for spec criteria.",
                config={
                    "method": "GET",
                    "url": "/shopflow/api/products",
                    "headers": {},
                    "assertions": [
                        {"type": "status_code", "operator": "eq", "expected": 200},
                        {"type": "response_time_ms", "operator": "lte", "expected": 500},
                    ],
                },
            )
        )

    return cases[:12]


def _try_gemini_generate(content: str, title: str, target_type: str) -> list[GeneratedCaseDraft] | None:
    if not settings.gemini_api_key:
        return None
    prompt = (
        "You are a senior QA automation engineer. Generate 4 to 6 executable JSON test cases "
        "covering positive, negative, boundary, and security categories for the specification below.\n"
        f"Title: {title}\nPreferred type: {target_type}\nSpec:\n{content}\n\n"
        "Return ONLY a JSON array of objects with keys: name, description, test_type ('ui'|'api'), "
        "category ('positive'|'negative'|'boundary'|'security'), priority ('P0'|'P1'|'P2'), rationale, config. "
        "For api tests, config has method, url, headers, body, assertions (types: status_code, response_time_ms, json_exists, json_equals, json_type, header_contains). "
        "For ui tests, config has steps array with {action, target, value}. Use /shopflow routes when matching e-commerce workflows."
    )
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    try:
        resp = httpx.post(
            endpoint,
            params={"key": settings.gemini_api_key},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=15.0,
        )
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        match = re.search(r"\[.*\]", text, re.S)
        if not match:
            return None
        parsed = json.loads(match.group(0))
        return [GeneratedCaseDraft.model_validate(item) for item in parsed[:10]]
    except Exception:
        return None


def _try_openai_generate(content: str, title: str, target_type: str) -> list[GeneratedCaseDraft] | None:
    if not settings.openai_api_key:
        return None
    prompt = (
        "Return ONLY a JSON array of 4 to 6 QA test cases with keys: name, description, test_type ('ui'|'api'), "
        "category ('positive'|'negative'|'boundary'|'security'), priority ('P0'|'P1'|'P2'), rationale, config. "
        f"Title: {title}\nPreferred type: {target_type}\nSpec:\n{content}"
    )
    try:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.openai_model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        text = resp.json()["choices"][0]["message"]["content"]
        match = re.search(r"\[.*\]", text, re.S)
        if not match:
            return None
        parsed = json.loads(match.group(0))
        return [GeneratedCaseDraft.model_validate(item) for item in parsed[:10]]
    except Exception:
        return None


def generate_test_cases(
    *,
    input_type: str,
    title: str,
    content: str,
    target_type: str = "auto",
    use_llm: bool = True,
) -> tuple[str, str, list[GeneratedCaseDraft], list[str]]:
    warnings: list[str] = []

    if input_type == "openapi":
        cases, spec_warnings = _extract_openapi_cases(content)
        warnings.extend(spec_warnings)
        if cases:
            return "rules", "openapi-deterministic-v1", cases, warnings

    if use_llm and settings.llm_provider == "gemini":
        llm_cases = _try_gemini_generate(content, title, target_type)
        if llm_cases:
            return "gemini", settings.gemini_model, llm_cases, warnings
        warnings.append("Gemini API call unavailable; fell back to deterministic rule engine.")

    if use_llm and settings.llm_provider == "openai":
        llm_cases = _try_openai_generate(content, title, target_type)
        if llm_cases:
            return "openai", settings.openai_model, llm_cases, warnings
        warnings.append("OpenAI API call unavailable; fell back to deterministic rule engine.")

    cases = _generate_rules_cases(content, title, target_type)
    return "rules", "deterministic-nlp-v1", cases, warnings
