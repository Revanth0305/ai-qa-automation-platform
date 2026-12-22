from __future__ import annotations

import time
import traceback
from typing import Any

from ..config import ensure_directories, settings
from ..security import validate_target_url


def _resolve_ui_url(raw_url: str) -> tuple[bool, str, str]:
    safe, reason, normalized = validate_target_url(raw_url, allow_internal_demo=True)
    if not safe:
        return False, reason, ""
    if reason == "internal_demo":
        return True, reason, f"{settings.internal_base_url}{normalized}"
    return True, reason, normalized


def execute_ui_test(
    config: dict[str, Any],
    *,
    run_id: int,
    case_id: int | str,
    capture_pass_screenshots: bool = False,
) -> dict[str, Any]:
    """Execute Playwright UI steps in headless Chromium and save failure screenshots."""
    ensure_directories()
    steps_cfg: list[dict[str, Any]] = config.get("steps") or []
    timeout_ms = int(config.get("timeout_ms") or settings.playwright_timeout_ms)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {
            "status": "error",
            "duration_ms": 0.0,
            "error_message": "Playwright Python package is not installed.",
            "stack_trace": "",
            "console_errors": [],
            "steps": [],
            "request_snapshot": None,
            "response_snapshot": None,
            "assertions_result": [],
            "screenshot_path": None,
        }

    step_logs: list[dict[str, Any]] = []
    console_errors: list[str] = []
    screenshot_filename: str | None = None
    overall_status = "passed"
    error_message = ""
    stack_trace = ""
    run_started = time.perf_counter()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                ],
            )
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            page = context.new_page()
            page.set_default_timeout(timeout_ms)

            page.on(
                "console",
                lambda msg: console_errors.append(f"[console.{msg.type}] {msg.text}")
                if msg.type == "error"
                else None,
            )
            page.on("pageerror", lambda err: console_errors.append(f"[pageerror] {err}"))

            for idx, step in enumerate(steps_cfg, start=1):
                action = str(step.get("action", "")).strip().lower()
                target = str(step.get("target", "")).strip()
                value = "" if step.get("value") is None else str(step.get("value"))
                step_started = time.perf_counter()
                step_status = "passed"
                detail = ""
                step_error = ""

                try:
                    if action == "goto":
                        ok, reason, resolved = _resolve_ui_url(target)
                        if not ok:
                            raise ValueError(f"SSRF Guard Blocked navigation: {reason}")
                        page.goto(resolved, wait_until="domcontentloaded", timeout=timeout_ms)
                        detail = f"Navigated to {target}"

                    elif action == "fill":
                        page.locator(target).first.fill(value, timeout=timeout_ms)
                        detail = f"Filled {target}"

                    elif action == "click":
                        page.locator(target).first.click(timeout=timeout_ms)
                        detail = f"Clicked {target}"

                    elif action == "select":
                        page.locator(target).first.select_option(value, timeout=timeout_ms)
                        detail = f"Selected '{value}' in {target}"

                    elif action == "press":
                        page.locator(target).first.press(value or "Enter", timeout=timeout_ms)
                        detail = f"Pressed {value or 'Enter'} on {target}"

                    elif action == "wait":
                        wait_ms = min(max(int(value or "500"), 50), 5000)
                        page.wait_for_timeout(wait_ms)
                        detail = f"Waited {wait_ms}ms"

                    elif action == "assert_visible":
                        page.locator(target).first.wait_for(state="visible", timeout=min(timeout_ms, 3500))
                        detail = f"Element {target} is visible"

                    elif action == "assert_hidden":
                        page.locator(target).first.wait_for(state="hidden", timeout=min(timeout_ms, 3500))
                        detail = f"Element {target} is hidden"

                    elif action == "assert_text":
                        loc = page.locator(target).first
                        loc.wait_for(state="visible", timeout=min(timeout_ms, 3500))
                        # Poll briefly for async text updates
                        deadline = time.perf_counter() + min(timeout_ms / 1000.0, 3.0)
                        actual_text = ""
                        while True:
                            actual_text = loc.inner_text(timeout=1500)
                            if value.lower() in actual_text.lower():
                                break
                            if time.perf_counter() >= deadline:
                                raise AssertionError(
                                    f"Expected '{value}' inside {target}, got '{actual_text[:180]}'"
                                )
                            page.wait_for_timeout(150)
                        detail = f"Verified '{value}' in {target}"

                    elif action == "assert_not_text":
                        actual_text = page.locator(target).first.inner_text(timeout=timeout_ms)
                        if value.lower() in actual_text.lower():
                            raise AssertionError(
                                f"Did not expect '{value}' inside {target}, but found it."
                            )
                        detail = f"Verified '{value}' absent from {target}"

                    elif action == "assert_value":
                        actual_val = page.locator(target).first.input_value(timeout=timeout_ms)
                        if value != actual_val:
                            raise AssertionError(f"Expected value '{value}', got '{actual_val}'")
                        detail = f"Verified value '{value}' in {target}"

                    elif action == "assert_url":
                        if value.lower() not in page.url.lower():
                            raise AssertionError(f"Expected URL containing '{value}', got '{page.url}'")
                        detail = f"Verified URL contains '{value}'"

                    elif action == "assert_console_clean":
                        if console_errors:
                            raise AssertionError(f"Console errors detected: {console_errors[0]}")
                        detail = "No console errors detected"

                    else:
                        raise ValueError(f"Unsupported UI step action: '{action}'")

                except Exception as exc:
                    step_status = "failed"
                    overall_status = "failed"
                    step_error = str(exc)
                    error_message = f"Step {idx} ({action} {target}): {exc}"
                    stack_trace = traceback.format_exc()
                    detail = step_error

                    # Automatic full-page failure screenshot capture!
                    fname = f"run_{run_id}_case_{case_id}_step_{idx}.png"
                    fpath = settings.screenshots_dir / fname
                    try:
                        page.screenshot(path=str(fpath), full_page=True)
                        screenshot_filename = fname
                    except Exception:
                        screenshot_filename = None

                step_dur = round((time.perf_counter() - step_started) * 1000.0, 1)
                step_logs.append(
                    {
                        "index": idx,
                        "action": action,
                        "target": target,
                        "value": value,
                        "status": step_status,
                        "duration_ms": step_dur,
                        "detail": detail,
                        "screenshot_path": screenshot_filename if step_status == "failed" else None,
                    }
                )
                if step_status == "failed":
                    break

            if overall_status == "passed" and capture_pass_screenshots:
                fname = f"run_{run_id}_case_{case_id}_pass.png"
                fpath = settings.screenshots_dir / fname
                try:
                    page.screenshot(path=str(fpath), full_page=True)
                    screenshot_filename = fname
                except Exception:
                    pass

            context.close()
            browser.close()

    except Exception as exc:
        overall_status = "error"
        error_message = f"Playwright Runner Error: {type(exc).__name__}: {exc}"
        stack_trace = traceback.format_exc()

    total_ms = round((time.perf_counter() - run_started) * 1000.0, 1)
    return {
        "status": overall_status,
        "duration_ms": total_ms,
        "error_message": error_message,
        "stack_trace": stack_trace,
        "console_errors": console_errors,
        "steps": step_logs,
        "request_snapshot": None,
        "response_snapshot": None,
        "assertions_result": [],
        "screenshot_path": screenshot_filename,
    }
