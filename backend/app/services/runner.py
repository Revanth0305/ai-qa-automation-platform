from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import TestCase, TestResult, TestRun, TestSuite
from .api_runner import execute_api_test
from .shopflow import get_or_create_fault_state
from .ui_runner import execute_ui_test


def _execute_run_worker(
    run_id: int,
    case_ids: list[int],
    asgi_app: Any,
    capture_pass_screenshots: bool = False,
) -> None:
    db: Session = SessionLocal()
    try:
        run = db.get(TestRun, run_id)
        if not run:
            return
        run.status = "running"
        db.commit()

        passed = 0
        failed = 0
        errors = 0
        total_start = time.perf_counter()

        for cid in case_ids:
            tc = db.get(TestCase, cid)
            if not tc:
                continue

            if tc.test_type == "ui":
                outcome = execute_ui_test(
                    tc.config,
                    run_id=run_id,
                    case_id=tc.id,
                    capture_pass_screenshots=capture_pass_screenshots,
                )
            else:
                outcome = execute_api_test(tc.config, asgi_app=asgi_app)

            status = outcome["status"]
            if status == "passed":
                passed += 1
            elif status == "failed":
                failed += 1
            else:
                errors += 1

            result = TestResult(
                run_id=run_id,
                test_case_id=tc.id,
                test_name=tc.name,
                test_type=tc.test_type,
                category=tc.category,
                priority=tc.priority,
                status=status,
                duration_ms=outcome["duration_ms"],
                error_message=outcome["error_message"],
                stack_trace=outcome["stack_trace"],
                console_errors=outcome["console_errors"],
                steps=outcome["steps"],
                request_snapshot=outcome["request_snapshot"],
                response_snapshot=outcome["response_snapshot"],
                assertions_result=outcome["assertions_result"],
                screenshot_path=outcome["screenshot_path"],
                triage_status="open" if status != "passed" else "resolved",
            )
            db.add(result)

            run.passed_tests = passed
            run.failed_tests = failed
            run.error_tests = errors
            run.duration_ms = round((time.perf_counter() - total_start) * 1000.0, 1)
            db.commit()

        run.finished_at = datetime.now(timezone.utc)
        run.duration_ms = round((time.perf_counter() - total_start) * 1000.0, 1)
        if errors > 0 and passed == 0 and failed == 0:
            run.status = "error"
        elif failed > 0 or errors > 0:
            run.status = "failed"
        else:
            run.status = "passed"
        db.commit()
    except Exception:
        run = db.get(TestRun, run_id)
        if run:
            run.status = "error"
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


def create_and_start_run(
    db: Session,
    *,
    asgi_app: Any,
    suite_id: int | None = None,
    test_case_id: int | None = None,
    async_mode: bool = True,
    capture_pass_screenshots: bool = False,
) -> TestRun:
    fault_state = get_or_create_fault_state(db)
    active_faults = fault_state.to_dict()
    target_mode = fault_state.mode

    if test_case_id is not None:
        tc = db.get(TestCase, test_case_id)
        if not tc:
            raise ValueError(f"Test case {test_case_id} not found.")
        suite = db.get(TestSuite, tc.suite_id)
        suite_name = suite.name if suite else "Single Test"
        cases = [tc]
        trigger = "single"
        resolved_suite_id = tc.suite_id
    elif suite_id is not None:
        suite = db.get(TestSuite, suite_id)
        if not suite:
            raise ValueError(f"Test suite {suite_id} not found.")
        cases = [c for c in suite.test_cases if c.enabled]
        suite_name = suite.name
        trigger = "suite"
        resolved_suite_id = suite.id
    else:
        cases = db.query(TestCase).filter(TestCase.enabled.is_(True)).order_by(TestCase.id).all()
        suite_name = "Full Regression Suite"
        trigger = "all"
        resolved_suite_id = None

    run = TestRun(
        suite_id=resolved_suite_id,
        suite_name=suite_name,
        trigger=trigger,
        status="queued",
        target_mode=target_mode,
        active_faults=active_faults,
        total_tests=len(cases),
        passed_tests=0,
        failed_tests=0,
        error_tests=0,
        duration_ms=0.0,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    case_ids = [c.id for c in cases]
    if async_mode:
        thread = threading.Thread(
            target=_execute_run_worker,
            args=(run.id, case_ids, asgi_app, capture_pass_screenshots),
            daemon=True,
        )
        thread.start()
    else:
        _execute_run_worker(run.id, case_ids, asgi_app, capture_pass_screenshots)
        db.refresh(run)

    return run


def detect_flaky_tests(db: Session) -> list[dict[str, Any]]:
    """Find test cases that have both passed and failed across recent executions."""
    rows = db.query(TestResult).order_by(TestResult.created_at.desc()).limit(300).all()
    grouped: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = r.test_name
        entry = grouped.setdefault(
            key,
            {
                "test_name": r.test_name,
                "test_type": r.test_type,
                "passed": 0,
                "failed": 0,
                "total": 0,
                "last_status": r.status,
            },
        )
        entry["total"] += 1
        if r.status == "passed":
            entry["passed"] += 1
        else:
            entry["failed"] += 1

    flaky = []
    for entry in grouped.values():
        if entry["passed"] >= 1 and entry["failed"] >= 1:
            entry["flake_rate"] = round((entry["failed"] / entry["total"]) * 100.0, 1)
            flaky.append(entry)
    flaky.sort(key=lambda x: x["flake_rate"], reverse=True)
    return flaky
