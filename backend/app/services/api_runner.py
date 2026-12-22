from __future__ import annotations

import asyncio
import concurrent.futures
import json
import time
import traceback
from typing import Any

import httpx

from ..config import settings
from ..security import validate_target_url


def _get_json_path(data: Any, path: str) -> tuple[bool, Any]:
    if not path:
        return False, None
    current = data
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list):
            try:
                idx = int(part)
                if 0 <= idx < len(current):
                    current = current[idx]
                else:
                    return False, None
            except ValueError:
                return False, None
        else:
            return False, None
    return True, current


def _matches_type(value: Any, expected_type: str) -> bool:
    t = expected_type.lower()
    if t == "string":
        return isinstance(value, str)
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "boolean":
        return isinstance(value, bool)
    if t == "array":
        return isinstance(value, list)
    if t == "object":
        return isinstance(value, dict)
    if t == "null":
        return value is None
    return False


def evaluate_assertions(
    *,
    assertions: list[dict[str, Any]],
    status_code: int,
    duration_ms: float,
    headers: dict[str, str],
    body_text: str,
    body_json: Any,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    lower_headers = {k.lower(): v for k, v in headers.items()}

    for idx, rule in enumerate(assertions or []):
        a_type = str(rule.get("type", "")).strip().lower()
        operator = str(rule.get("operator", "eq")).strip().lower()
        target = str(rule.get("target", "")).strip()
        expected = rule.get("expected")
        actual: Any = None
        passed = False
        message = ""

        if a_type == "status_code":
            actual = status_code
            if operator == "in" and isinstance(expected, list):
                passed = actual in expected
                message = f"Expected status in {expected}, got {actual}"
            elif operator == "gte":
                passed = actual >= int(expected)
                message = f"Expected status >= {expected}, got {actual}"
            elif operator == "lte":
                passed = actual <= int(expected)
                message = f"Expected status <= {expected}, got {actual}"
            else:
                passed = actual == int(expected)
                message = f"Expected status {expected}, got {actual}"

        elif a_type == "response_time_ms":
            actual = round(duration_ms, 1)
            threshold = float(expected if expected is not None else 500)
            passed = actual <= threshold
            message = f"Expected latency <= {threshold:.0f}ms, got {actual:.1f}ms"

        elif a_type == "json_exists":
            found, val = _get_json_path(body_json, target)
            actual = val if found else "<missing>"
            passed = found
            message = f"Field '{target}' {'exists' if found else 'is missing'}"

        elif a_type == "json_equals":
            found, val = _get_json_path(body_json, target)
            actual = val if found else "<missing>"
            if isinstance(expected, (int, float)) and isinstance(val, (int, float)) and not isinstance(val, bool):
                passed = found and abs(float(val) - float(expected)) < 1e-6
            else:
                passed = found and val == expected
            message = f"Field '{target}': expected {expected!r}, got {actual!r}"

        elif a_type == "json_type":
            found, val = _get_json_path(body_json, target)
            actual = type(val).__name__ if found else "<missing>"
            passed = found and _matches_type(val, str(expected))
            message = f"Field '{target}' type: expected {expected}, got {actual}"

        elif a_type == "json_contains":
            found, val = _get_json_path(body_json, target)
            actual = val if found else "<missing>"
            if not found:
                passed = False
            elif isinstance(val, str):
                passed = str(expected).lower() in val.lower()
            elif isinstance(val, list):
                passed = expected in val
            else:
                passed = str(expected) in str(val)
            message = f"Field '{target}' contains {expected!r}: got {actual!r}"

        elif a_type == "header_exists":
            key = target.lower()
            passed = key in lower_headers
            actual = lower_headers.get(key, "<missing>")
            message = f"Header '{target}' {'present' if passed else 'missing'}"

        elif a_type == "header_contains":
            key = target.lower()
            actual = lower_headers.get(key, "<missing>")
            passed = key in lower_headers and str(expected).lower() in actual.lower()
            message = f"Header '{target}' contains {expected!r}, got {actual!r}"

        elif a_type == "header_equals":
            key = target.lower()
            actual = lower_headers.get(key, "<missing>")
            passed = key in lower_headers and actual.lower() == str(expected).lower()
            message = f"Header '{target}' equals {expected!r}, got {actual!r}"

        elif a_type == "body_contains":
            actual = body_text[:200]
            passed = str(expected).lower() in body_text.lower()
            message = f"Body contains {expected!r}"

        elif a_type == "body_not_contains":
            actual = body_text[:200]
            passed = str(expected).lower() not in body_text.lower()
            message = f"Body does not contain {expected!r}"

        else:
            passed = False
            actual = f"unsupported assertion '{a_type}'"
            message = f"Unsupported assertion type: {a_type}"

        results.append(
            {
                "index": idx,
                "type": a_type,
                "target": target,
                "operator": operator,
                "expected": expected,
                "actual": actual,
                "passed": passed,
                "message": message,
            }
        )

    return results


async def _run_internal_asgi(
    asgi_app: Any,
    method: str,
    path: str,
    headers: dict[str, str],
    body: Any,
    timeout: float,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=asgi_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testpilot.internal", timeout=timeout) as client:
        kwargs: dict[str, Any] = {"headers": headers}
        if body is not None and method in ("POST", "PUT", "PATCH"):
            kwargs["json"] = body
        return await client.request(method, path, **kwargs)


def execute_api_test(config: dict[str, Any], *, asgi_app: Any = None) -> dict[str, Any]:
    method = str(config.get("method", "GET")).upper()
    raw_url = str(config.get("url", "")).strip()
    headers = {str(k): str(v) for k, v in (config.get("headers") or {}).items()}
    body = config.get("body")
    assertions = config.get("assertions") or [{"type": "status_code", "operator": "eq", "expected": 200}]

    safe, reason, normalized_url = validate_target_url(raw_url, allow_internal_demo=True)
    request_snapshot = {
        "method": method,
        "url": raw_url,
        "headers": headers,
        "body": body,
    }
    if not safe:
        return {
            "status": "error",
            "duration_ms": 0.0,
            "error_message": f"SSRF Guard Blocked Request: {reason}",
            "stack_trace": "",
            "console_errors": [],
            "steps": [
                {
                    "index": 1,
                    "action": "ssrf_guard",
                    "target": raw_url,
                    "status": "failed",
                    "duration_ms": 0.0,
                    "detail": reason,
                }
            ],
            "request_snapshot": request_snapshot,
            "response_snapshot": None,
            "assertions_result": [],
            "screenshot_path": None,
        }

    started = time.perf_counter()
    try:
        if reason == "internal_demo" and asgi_app is not None:
            coro = _run_internal_asgi(
                asgi_app, method, normalized_url, headers, body, settings.api_timeout_seconds
            )
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                response = asyncio.run(coro)
            else:
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    response = pool.submit(asyncio.run, coro).result()
        else:
            target = normalized_url
            if reason == "internal_demo":
                target = settings.internal_base_url + normalized_url
            kwargs: dict[str, Any] = {"headers": headers, "timeout": settings.api_timeout_seconds}
            if body is not None and method in ("POST", "PUT", "PATCH"):
                kwargs["json"] = body
            response = httpx.request(method, target, **kwargs)

        duration_ms = round((time.perf_counter() - started) * 1000.0, 1)
        resp_headers = dict(response.headers)
        body_text = response.text
        try:
            body_json = response.json()
        except Exception:
            body_json = None

        response_snapshot = {
            "status_code": response.status_code,
            "duration_ms": duration_ms,
            "headers": resp_headers,
            "body": body_json if body_json is not None else body_text[:4000],
        }

        assertions_result = evaluate_assertions(
            assertions=assertions,
            status_code=response.status_code,
            duration_ms=duration_ms,
            headers=resp_headers,
            body_text=body_text,
            body_json=body_json,
        )
        failed = [a for a in assertions_result if not a["passed"]]
        status = "failed" if failed else "passed"
        error_message = "; ".join(a["message"] for a in failed) if failed else ""

        steps = [
            {
                "index": 1,
                "action": f"http_{method.lower()}",
                "target": raw_url,
                "status": "passed",
                "duration_ms": duration_ms,
                "detail": f"HTTP {response.status_code} ({duration_ms:.1f}ms)",
            }
        ]
        for i, a in enumerate(assertions_result, start=2):
            steps.append(
                {
                    "index": i,
                    "action": f"assert_{a['type']}",
                    "target": a["target"] or a["type"],
                    "status": "passed" if a["passed"] else "failed",
                    "duration_ms": 0.0,
                    "detail": a["message"],
                }
            )

        return {
            "status": status,
            "duration_ms": duration_ms,
            "error_message": error_message,
            "stack_trace": "" if not failed else json.dumps(failed, indent=2, default=str),
            "console_errors": [],
            "steps": steps,
            "request_snapshot": request_snapshot,
            "response_snapshot": response_snapshot,
            "assertions_result": assertions_result,
            "screenshot_path": None,
        }
    except Exception as exc:
        duration_ms = round((time.perf_counter() - started) * 1000.0, 1)
        return {
            "status": "error",
            "duration_ms": duration_ms,
            "error_message": f"{type(exc).__name__}: {exc}",
            "stack_trace": traceback.format_exc(),
            "console_errors": [],
            "steps": [
                {
                    "index": 1,
                    "action": f"http_{method.lower()}",
                    "target": raw_url,
                    "status": "failed",
                    "duration_ms": duration_ms,
                    "detail": str(exc),
                }
            ],
            "request_snapshot": request_snapshot,
            "response_snapshot": None,
            "assertions_result": [],
            "screenshot_path": None,
        }
